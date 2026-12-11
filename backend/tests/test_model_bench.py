"""License detection used by /pick-model (eval/model_bench.py) to keep non-commercial models
out of config/models.yaml. Offline: works on the license text Ollama bundles with a model."""

import pytest
from eval.model_bench import PERMISSIVE_LICENSES, license_name


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\n   Apache License\n   Version 2.0, January 2004\n", "Apache-2.0"),
        ("MIT License\n\nCopyright (c) Microsoft Corporation.", "MIT"),
        (
            "Copyright (c) 2025\n\nPermission is hereby granted, free of charge, to any person",
            "MIT",
        ),
        (
            "Qwen RESEARCH LICENSE AGREEMENT\n\nQwen RESEARCH LICENSE AGREEMENT Release Date",
            "Qwen-Research (non-commercial)",
        ),
        ("", "unknown"),
    ],
)
def test_license_name_recognizes_bundled_license_texts(text, expected):
    assert license_name(text) == expected


def test_only_apache_and_mit_count_as_permissive():
    assert PERMISSIVE_LICENSES == {"Apache-2.0", "MIT"}
    assert "Qwen-Research (non-commercial)" not in PERMISSIVE_LICENSES
