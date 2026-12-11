import re
from pathlib import Path

PIPELINE_FILE = Path(__file__).resolve().parents[1] / "azure-pipelines.yml"


def test_packaging_and_deployment_require_successful_dev_ci():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")
    stage_names = re.findall(r"^  - stage: (\w+)$", pipeline, re.MULTILINE)

    assert stage_names == ["Quality", "Package", "DeployDevelopment"]
    package_start = pipeline.index("- stage: Package")
    deploy_start = pipeline.index("- stage: DeployDevelopment")
    package = pipeline[package_start:deploy_start]
    deploy = pipeline[deploy_start:]

    assert "dependsOn: Quality" in package
    assert "dependsOn: Package" in deploy
    for stage in (package, deploy):
        assert "succeeded()" in stage
        assert "in(variables['Build.Reason'], 'IndividualCI', 'BatchedCI')" in stage
        assert "eq(variables['Build.SourceBranch'], 'refs/heads/dev')" in stage


def test_pipeline_deploys_only_to_staging():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")

    assert pipeline.count("- deployment:") == 1
    assert pipeline.count("- task: AzureWebApp@1") == 1
    assert "deployToSlotOrASE: true" in pipeline
    assert "slotName: staging" in pipeline
    assert "flask-production" not in pipeline
    assert "Swap Slots" not in pipeline
