import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "create_native_config.py"
spec = importlib.util.spec_from_file_location("edulink_native_config", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)


def test_native_config_binds_school_identity_only_inside_native_config():
    value = module.create_config({
        "school_id": 23, "school_slug": "Green-Hill-23", "school_name": "Green Hill School",
        "app": "parent", "version": "1.0.0", "version_code": 7,
        "app_id": "ug.edulink.greenhill23.parent", "api_base_url": "https://api.greenhill.edulink.example",
        "branding": {"primary_color": "#123456", "secondary_color": "#abcdef"},
    })
    assert value["schoolId"] == 23
    assert value["schoolSlug"] == "greenhill23"
    assert value["nativeCode"] == 7
    assert value["apiBaseUrl"].startswith("https://")
    assert value["primaryColor"] == "#123456"


def test_native_config_rejects_http_api_and_unknown_app_shell():
    context = {"school_id": 1, "school_slug": "school", "app": "parent", "api_base_url": "http://api.example"}
    with pytest.raises(ValueError):
        module.create_config(context)
    context["app"] = "superadmin"
    context["api_base_url"] = "https://api.example"
    with pytest.raises(ValueError):
        module.create_config(context)
