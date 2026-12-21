"""HA downloads this add-on's image from GHCR instead of building it (decision 0070); the workflow
.github/workflows/publish.yml builds and pushes it for every architecture."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
WORKFLOW = ADDON.parent / ".github" / "workflows" / "publish.yml"


def test_ha_downloads_the_image_the_workflow_publishes():
    config = (ADDON / "config.yaml").read_text(encoding="utf-8")
    slug = re.search(r"^slug: (\S+)$", config, re.M)[1]
    assert re.search(rf'^image: "ghcr\.io/jim2506/\{{arch\}}-addon-{slug}"$', config, re.M)
    workflow = WORKFLOW.read_text(encoding="utf-8")
    archs = re.search(r"^arch: \[(.*)\]$", config, re.M)[1]
    assert re.search(rf"^ +arch: \[{re.escape(archs)}\]$", workflow, re.M)  # every architecture is built
    assert re.search(rf"^ +addon: \[.*\b{slug}\b.*\]$", workflow, re.M)
    build = dict(re.findall(r"^  (\w+): (\S+)$", (ADDON / "build.yaml").read_text(encoding="utf-8"), re.M))
    assert sorted(build) == sorted(archs.split(", "))  # the workflow takes the base image from build.yaml
