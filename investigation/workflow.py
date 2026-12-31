"""The investigation as a LangGraph state machine.

route -> retrieve -> expand -> reason -> (gather more, once) -> verify
"""

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.schemas import CodeEvidence, Hypothesis, Report
from investigation.llm import generate_grounded_report, normalize_string_list
from investigation.verifier import strip_unknown_citations, verify_evidence
from retrieval.search import Searcher, fits_entirely, repository_map, select, term_search

VERDICTS = {"confirmed", "not_present", "partially_present", "insufficient_evidence"}
NEIGHBOUR_TYPES = {"CALLS", "REFERENCE", "INHERITS"}


class State(TypedDict, total=False):
    question: str
    investigation_type: str
    chunks: list[dict]
    whole_repository: bool
    links: dict[str, tuple[str, str]]
    relations: list[str]
    paths: list[list[str]]
    result: dict | None
    error: str | None
    rounds: int


def classify(question: str) -> str:
    text = question.lower()
    if re.search(r"\b(architecture|structure|design|organi[sz]ed|overview)\b", text):
        return "architecture"
    if re.search(r"\b(bug|why|error|fail\w*|crash\w*|slow|wrong|broken|reject\w*|insert\w*)\b", text):
        return "bug"
    return "feature"


def _symbol_node(chunk: dict) -> str:
    return f"symbol:{chunk['path']}:{chunk['symbol']}" if chunk["symbol"] else f"module:{chunk['path']}"


class InvestigationWorkflow:
    def __init__(self, graph, chunks, commit_sha: str, repo_id: str, repo_root: str | None = None):
        self.graph = graph
        self.chunks = chunks
        self.commit_sha = commit_sha
        self.repo_id = repo_id
        self.repo_root = repo_root
        self.searcher = Searcher(chunks)
        self.by_node: dict[str, list[dict]] = {}
        for chunk in chunks:
            self.by_node.setdefault(_symbol_node(chunk), []).append(chunk)

    def investigate(self, repo: str, question: str, max_graph_nodes: int = 30, max_graph_depth: int = 2):
        self.max_nodes, self.max_depth = max_graph_nodes, max_graph_depth
        state = self._build().invoke({"question": question, "rounds": 0})
        return self._report(repo, state)

    def _build(self):
        builder = StateGraph(State)
        for name, node in [("route", self._route), ("retrieve", self._retrieve), ("expand", self._expand),
                           ("reason", self._reason), ("gather", self._gather)]:
            builder.add_node(name, node)
        builder.add_edge(START, "route")
        builder.add_edge("route", "retrieve")
        builder.add_edge("retrieve", "expand")
        builder.add_edge("expand", "reason")
        builder.add_conditional_edges("reason", self._next_step, {"gather": "gather", "done": END})
        builder.add_edge("gather", "reason")
        return builder.compile()

    # -- nodes -------------------------------------------------------------

    def _route(self, state: State):
        return {"investigation_type": classify(state["question"])}

    def _retrieve(self, state: State):
        budget = get_settings().max_context_chars
        whole = fits_entirely(self.chunks, budget)
        if whole:
            order = {c["chunk_id"]: i for i, c in enumerate(self.searcher.rank(state["question"], len(self.chunks)))}
            chosen = sorted(whole, key=lambda c: order.get(c["chunk_id"], len(order)))
            return {"chunks": chosen, "whole_repository": True}
        # Part of the budget is kept for code reached through the dependency graph.
        chosen = select(self.searcher.rank(state["question"]), int(budget * 0.7))
        return {"chunks": chosen, "whole_repository": False}

    def _neighbours(self, seeds: list[str]):
        """Callers and callees of the seeds, nearest and strongest first."""
        frontier, seen, found = list(seeds), set(seeds), []
        for depth in range(1, self.max_depth + 1):
            reached = []
            for position, node in enumerate(frontier):
                if node not in self.graph or node.startswith("module:") and depth > 1:
                    continue
                for source, target, data in [*self.graph.out_edges(node, data=True),
                                             *self.graph.in_edges(node, data=True)]:
                    other = target if source == node else source
                    if data.get("edge_type") not in NEIGHBOUR_TYPES or other in seen or other not in self.by_node:
                        continue
                    seen.add(other)
                    outgoing = 1.0 if source == node else 0.8
                    test = 0.3 if self.by_node[other][0].get("is_test") else 1.0
                    score = data["weight"] * outgoing * test / (depth * (1 + position * 0.25))
                    reached.append((score, other, data))
            reached.sort(key=lambda item: -item[0])
            found.extend(reached)
            frontier = [other for _, other, _ in reached[:8]]
        return sorted(found, key=lambda item: -item[0])[: self.max_nodes]

    def _expand(self, state: State):
        chosen = list(state["chunks"])
        links: dict[str, tuple[str, str]] = {}
        budget = get_settings().max_context_chars
        if not state["whole_repository"]:
            have = {c["chunk_id"] for c in chosen}
            used = sum(len(c["source"]) for c in chosen)
            seeds = list(dict.fromkeys(_symbol_node(c) for c in chosen if not c.get("is_test")))[:6]
            for _, node, data in self._neighbours(seeds):
                chunk = self.by_node[node][0]
                if chunk["chunk_id"] not in have and used + len(chunk["source"]) <= budget:
                    chosen.append(chunk)
                    have.add(chunk["chunk_id"])
                    used += len(chunk["source"])
                    links[chunk["chunk_id"]] = (data["edge_type"], data["confidence"])
            # Whatever the graph did not need goes back to search results.
            for chunk in self.searcher.rank(state["question"]):
                if chunk["chunk_id"] not in have and used + len(chunk["source"]) <= budget:
                    if select([*chosen, chunk], budget, per_file=8)[-1:] == [chunk]:
                        chosen.append(chunk)
                        have.add(chunk["chunk_id"])
                        used += len(chunk["source"])
        relations, paths = self._relations(chosen)
        return {"chunks": chosen, "links": links, "relations": relations, "paths": paths}

    def _relations(self, chunks: list[dict]):
        nodes = {_symbol_node(c) for c in chunks}
        relations, paths = [], []
        for source, target, data in self.graph.edges(data=True):
            if data.get("edge_type") not in NEIGHBOUR_TYPES or source not in nodes or target not in self.graph:
                continue
            names = [node.split(":", 2)[-1] for node in (source, target)]
            verb = {"CALLS": "calls", "REFERENCE": "passes or uses", "INHERITS": "inherits from"}[data["edge_type"]]
            note = "" if data["confidence"] == "high" else " (name match only)"
            where = self.graph.nodes[target].get("path")
            relations.append(f"{names[0]} {verb} {names[1]} [{where}]{note}")
            if data["edge_type"] == "CALLS" and target in nodes and data["confidence"] == "high":
                paths.append(names)
        return relations[:30], paths[:20]

    def _evidence(self, state: State) -> list[CodeEvidence]:
        items = []
        for index, chunk in enumerate(state["chunks"], start=1):
            edge_type, confidence = state.get("links", {}).get(chunk["chunk_id"], (None, None))
            items.append(CodeEvidence(
                evidence_id=f"E{index}", repo_id=self.repo_id, commit_sha=self.commit_sha,
                path=chunk["path"], symbol=chunk["symbol"], start_line=chunk["start_line"],
                end_line=chunk["end_line"], excerpt=chunk["source"],
                edge_type=edge_type, edge_confidence=confidence,
            ))
        return items

    def _reason(self, state: State):
        focus = [c["path"] for c in state["chunks"]]
        result = generate_grounded_report(
            state["question"],
            self._evidence(state),
            repository_map=repository_map(self.chunks, focus, 1800),
            relations=state["relations"],
            term_hits=term_search(state["question"], self.chunks),
            whole_repository=state["whole_repository"],
            may_request_more=state["rounds"] == 0 and not state["whole_repository"],
        )
        if result and "llm_error" in result:
            # A failed follow-up round keeps the answer already obtained.
            return {"error": result["llm_error"], "result": state.get("result")}
        return {"result": result}

    def _next_step(self, state: State) -> str:
        result = state.get("result") or {}
        wants_more = result.get("final_verdict") == "insufficient_evidence" and result.get("need")
        return "gather" if wants_more and state["rounds"] == 0 and not state["whole_repository"] else "done"

    def _gather(self, state: State):
        """One targeted retrieval round for what the model said was missing."""
        wanted = normalize_string_list(state["result"].get("need"), ("name", "symbol", "file"))[:4]
        budget = get_settings().max_context_chars
        have = {c["chunk_id"] for c in state["chunks"]}
        fresh = []
        for term in wanted:
            named = [c for c in self.chunks if c["symbol"] and c["symbol"].lower().split(".")[-1]
                     == term.lower().split(".")[-1].strip("()")]
            ranked = [*named[:2], *self.searcher.rank(term, 8)]
            fresh.extend([c for c in ranked if c["chunk_id"] not in have][:3])
            have.update(c["chunk_id"] for c in fresh)
        # New material first, then as much of the earlier context as still fits.
        chosen = select([*fresh, *state["chunks"]], budget, per_file=10)
        relations, paths = self._relations(chosen)
        return {"chunks": chosen, "relations": relations, "paths": paths, "rounds": 1}

    # -- report ------------------------------------------------------------

    def _report(self, repo: str, state: State) -> Report:
        evidence = self._evidence(state)
        citation_warnings = []
        if self.repo_root:
            evidence, citation_warnings = verify_evidence(evidence, self.repo_root)
        ids = {item.evidence_id for item in evidence}
        result = state.get("result")

        summary = "Insufficient evidence was retrieved from the pinned snapshot."
        claim = "insufficient_evidence"
        explanation = "The repository evidence was insufficient for a definitive answer."
        support, missing = [], ["Relevant symbol or source chunk."]
        if evidence:
            top = evidence[0]
            summary = (
                f"Most relevant evidence points to {top.symbol or top.path} "
                f"(lines {top.start_line}-{top.end_line}). This is a static retrieval hypothesis, "
                "not confirmed runtime evidence."
            )
            claim = f"The behavior described by the question may be related to {top.symbol or top.path}."
            explanation = (
                "Static retrieval found relevant-looking source, but the available evidence "
                "does not establish the answer without runtime or repository-specific verification."
            )
            support, missing = [top.evidence_id], ["Targeted runtime reproduction."]
        hypotheses = [Hypothesis(claim=claim, status="uncertain", supporting_evidence=support,
                                 missing_evidence=missing)]
        verdict, confidence = "insufficient_evidence", "low"
        alternatives = ["Dynamic behavior or an unindexed file may explain the issue."]
        steps = ["Inspect the cited source lines.", "Reproduce the issue in a separate test environment."]
        limitations = ["Static analysis only; repository code is not executed.", "Call resolution can be heuristic."]

        if result:
            def text(key, fallback):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return strip_unknown_citations(value.strip(), ids)
                return fallback

            def texts(value, *keys):
                return [strip_unknown_citations(s, ids) for s in normalize_string_list(value, keys)]

            summary, explanation = text("summary", summary), text("explanation", explanation)
            if result.get("final_verdict") in VERDICTS:
                verdict = result["final_verdict"]
            if result.get("confidence") in {"high", "medium", "low"}:
                confidence = result["confidence"]
            raw = result.get("hypotheses")
            parsed = [
                Hypothesis(
                    claim=strip_unknown_citations(str(item.get("claim") or item.get("hypothesis")), ids),
                    status=item.get("status") if item.get("status") in {"supported", "uncertain", "disconfirmed"}
                    else "uncertain",
                    supporting_evidence=[e for e in texts(item.get("supporting_evidence"), "evidence_id") if e],
                    disconfirming_evidence=texts(item.get("disconfirming_evidence"), "evidence_id"),
                    missing_evidence=texts(item.get("missing_evidence"), "evidence", "missing"),
                )
                for item in (raw if isinstance(raw, list) else [])[:3]
                if isinstance(item, dict) and (item.get("claim") or item.get("hypothesis"))
            ]
            hypotheses = parsed or hypotheses
            alternatives = texts(result.get("alternative_explanations"), "explanation", "alternative", "reason")
            steps = texts(result.get("recommended_debugging_steps"), "step", "action", "recommendation")
            limitations = texts(result.get("limitations"), "limitation", "reason", "text")

        warnings = [
            "LLM claim generation used." if result else "No LLM claim generation; report is retrieval-grounded fallback.",
            *citation_warnings,
        ]
        if state.get("error") and not result:
            warnings.append(state["error"])
        return Report(
            repo=repo, commit_sha=self.commit_sha, question=state["question"],
            investigation_type=state["investigation_type"], summary=summary, final_verdict=verdict,
            confidence=confidence, explanation=explanation, root_cause_hypotheses=hypotheses,
            execution_paths=state.get("paths", []), evidence=evidence,
            alternative_explanations=alternatives, recommended_debugging_steps=steps,
            limitations=limitations, warnings=warnings,
        )
