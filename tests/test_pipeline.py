import re
from pathlib import Path

PIPELINE_FILE = Path(__file__).resolve().parents[1] / "azure-pipelines.yml"


def test_only_successful_dev_ci_packages_a_deployment_zip():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")
    stage_names = re.findall(r"^  - stage: (\w+)$", pipeline, re.MULTILINE)

    assert stage_names == ["Quality", "Package", "Deploy"]
    package_start = pipeline.index("- stage: Package")
    deploy_start = pipeline.index("- stage: Deploy\n")
    package = pipeline[package_start:deploy_start]

    assert "dependsOn: Quality" in package
    assert "succeeded()" in package
    assert "in(variables['Build.Reason'], 'IndividualCI', 'BatchedCI')" in package
    assert "eq(variables['Build.SourceBranch'], 'refs/heads/dev')" in package


def test_staging_and_production_share_a_serialized_ci_deploy_stage():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")
    deploy = pipeline.split("- stage: Deploy\n", 1)[1]
    stage_config = deploy.split("jobs:", 1)[0]

    assert "lockBehavior: sequential" in stage_config
    assert "not(canceled())" in stage_config
    assert "in(variables['Build.Reason'], 'IndividualCI', 'BatchedCI')" in stage_config
    assert "eq(dependencies.Quality.result, 'Succeeded')" in stage_config
    assert "'refs/heads/dev'), eq(dependencies.Package.result, 'Succeeded')" in stage_config
    assert "'refs/heads/main'), eq(dependencies.Package.result, 'Skipped')" in stage_config


def test_staging_records_a_new_tree_only_after_the_zip_deploys():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")
    deploy = pipeline.split("- stage: Deploy\n", 1)[1]
    staging = deploy.split("${{ else }}:", 1)[0]

    assert "${{ if eq(variables['Build.SourceBranch'], 'refs/heads/dev') }}:" in staging
    assert "deployToSlotOrASE: true" in staging
    assert "slotName: staging" in staging
    pending = staging.index("DEPLOYED_APP_GIT_TREE=pending")
    install = staging.index("- task: AzureWebApp@1")
    recorded = staging.index('DEPLOYED_APP_GIT_TREE="$deployed_tree"')
    assert pending < install < recorded
    assert "--slot-settings" not in staging


def test_production_verifies_the_exact_tree_before_swapping_without_an_approval_job():
    pipeline = PIPELINE_FILE.read_text(encoding="utf-8")
    production = pipeline.split("${{ else }}:", 1)[1]
    verify, swap = production.split("- task: AzureAppServiceManage@0", 1)

    assert "- job: PromoteProduction" in verify
    assert "DEPLOYED_APP_GIT_TREE" in verify
    assert 'if [[ "$staged_tree" != "$reviewed_tree" ]]' in verify
    assert "exit 1" in verify
    assert "Action: Swap Slots" in swap
    assert "SourceSlot: staging" in swap
    assert "SwapWithProduction: true" in swap
    assert "environment:" not in production
    assert "ManualValidation@" not in production
    assert "AzureWebApp@" not in production
