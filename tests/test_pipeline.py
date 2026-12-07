from pathlib import Path

PIPELINE_FILE = Path(__file__).resolve().parents[1] / "azure-pipelines.yml"


def test_production_swap_is_bound_to_the_staged_git_tree():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")

    verification_job = pipeline.index("- job: VerifyStagingRevision")
    swap_job = pipeline.index("- deployment: SwapProduction")

    assert "DEPLOYED_GIT_COMMIT" in pipeline
    assert "DEPLOYED_GIT_TREE" in pipeline
    assert "Compare staging and main Git trees" in pipeline
    assert verification_job < swap_job
    assert "dependsOn: VerifyStagingRevision" in pipeline[swap_job:]
    assert "--slot-settings" not in pipeline
