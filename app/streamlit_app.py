import tempfile
from pathlib import Path

import streamlit as st

from graphdb.builder import build_graph
from ingestion.github_client import clone_public_repo, pin_local_repo, IngestionError
from investigation.workflow import InvestigationWorkflow
from retrieval.chunker import build_chunks

st.set_page_config(page_title="RepoMind", layout="wide")
st.title("RepoMind - Autonomous Codebase Intelligence")

repo_input = st.text_input("Repository", placeholder="Owner/repo or GitHub URL")
question = st.text_area("Investigation question", placeholder="Why does the authentication flow fail?")

if st.button("Investigate", type="primary"):
    if not repo_input or not question:
        st.warning("Enter both a repository and a question.")
    else:
        try:
            with st.spinner("Ingesting and indexing pinned snapshot..."):
                if Path(repo_input).is_absolute() and (Path(repo_input) / ".git").exists():
                    repo_root, commit = pin_local_repo(repo_input, tempfile.gettempdir())
                    repo_id = Path(repo_input).name
                elif repo_input.count("/") <= 1:
                    url = f"https://github.com/{repo_input.strip('/')}"
                    repo_root, commit = clone_public_repo(url, tempfile.gettempdir())
                    repo_id = repo_input.strip("/")
                else:
                    repo_root, commit = clone_public_repo(repo_input, tempfile.gettempdir())
                    repo_id = repo_input.rstrip("/").split("/")[-1].removesuffix(".git")

                graph, modules = build_graph(repo_root, commit)
                chunks = build_chunks(repo_root, commit, repo_id)
                report = InvestigationWorkflow(
                    graph, chunks, commit, repo_id, repo_root
                ).investigate(repo_id, question)

            left, right = st.columns([1, 2])
            with left:
                st.subheader("Repository")
                st.code(f"{repo_id}@{commit}")
                st.metric("Python modules parsed", len(modules))
                st.metric("Evidence chunks", len(chunks))
                st.subheader("Final verdict")
                verdict_labels = {
                    "confirmed": "Confirmed",
                    "not_present": "Not present",
                    "partially_present": "Partially present",
                    "insufficient_evidence": "Insufficient evidence",
                }
                st.success(verdict_labels.get(report.final_verdict, report.final_verdict))
                st.caption(f"Confidence: {report.confidence.upper()}")
                st.subheader("Explanation")
                st.write(report.explanation)
                st.subheader("Technical summary")
                st.write(report.summary)
                for hypothesis in report.root_cause_hypotheses:
                    st.markdown(f"**{hypothesis.status.upper()}**: {hypothesis.claim}")
            with right:
                st.subheader("Evidence")
                for item in report.evidence:
                    with st.expander(f"{item.evidence_id}: {item.path}:{item.start_line}-{item.end_line}"):
                        st.code(item.excerpt, language="python")
                        st.caption(f"Symbol: {item.symbol or 'module'}")
                        st.caption(
                            f"Verified within commit {item.commit_sha} at "
                            f"{item.path}:{item.start_line}-{item.end_line}"
                        )

                st.subheader("Alternative explanations")
                for item in report.alternative_explanations:
                    st.markdown(f"- {item}")

                st.subheader("Recommended debugging steps")
                for item in report.recommended_debugging_steps:
                    st.markdown(f"- {item}")

                st.subheader("Diagnostics")
                st.write({"warnings": report.warnings, "limitations": report.limitations})
        except (IngestionError, RuntimeError, OSError) as exc:
            st.error(str(exc))
