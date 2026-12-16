"""L8-PKGDIGEST (CONSTELLATION-ADVANCE-2, SCE issue 76; master ruling MC-A448): ``tools/package_digest.py``.

The release's package digest is sha256 over ``src/l9_semantic_compiler`` at a commit. It is read
from ``git archive``, excludes ``__pycache__`` and ``*.pyc``, and sorts paths in code-unit order.
Website-Bot's ``packageDigest`` computes the same value once its ``digestDirectory`` sorts with
``comparePaths``. The witnesses:

1. **Pinned value.** The canonicalization of the 98 package files at ``9294e4ef`` (compiler v0.19.0,
   Website-Bot's pin) gives ``sha256:f426a7c5…``. The manifest below was taken from ``git archive``
   at that commit. The same value was computed independently by a line-for-line JavaScript port of
   Website-Bot ``src/services/hashing.ts`` ``digestDirectory`` with ``comparePaths`` order. Under
   ``localeCompare`` the port reproduces Website-Bot's recorded ``sha256:0ab8c712…`` byte for byte.
   The manifest is embedded so the test does not depend on how deep CI clones history.
2. **The '_' vs '.' case.** Code-unit order puts ``conformance.py`` before ``conformance_ir.py``,
   because '.' (U+002E) sorts before '_' (U+005F). ICU ``localeCompare`` reverses the pair. Both
   expected digests come from the JavaScript port.
3. **Reproducibility.** The same commit gives the same digest from two independent ``git archive``
   reads, and the result matches the manifest-level canonicalization of the same files.
4. **Refusals.** A symbolic link in the package tree and an unknown commit both fail closed.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "package_digest", _ROOT / "tools" / "package_digest.py"
)
assert _SPEC is not None and _SPEC.loader is not None
package_digest = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = package_digest
_SPEC.loader.exec_module(package_digest)

PIN_COMMIT = "9294e4ef50621e922fb3d68335c1f9d36a004a0a"
PIN_DIGEST = "sha256:f426a7c5dc62d002645e04e7e9fbf76ac815c805b5b11196b166367f9ce6c45d"
# Website-Bot config/semantic-compiler.json at the same commit, computed with localeCompare.
PIN_DIGEST_LOCALE_COMPARE = (
    "sha256:0ab8c712d4e969850e7ffaa52f5ba0b48851a3f53a9af83367e24a0139056f6f"
)

# (path relative to src/l9_semantic_compiler, sha256 of the bytes, byte length) at PIN_COMMIT,
# from `git archive 9294e4ef src/l9_semantic_compiler`, in code-unit order.
PIN_MANIFEST = (
    (
        "__init__.py",
        "d3c1cfe2e4f261c5ed2680dbb0ebce914cce5adb8f5f36da3d6bea74724d4cd3",
        401,
    ),
    (
        "__main__.py",
        "935a1c1166b0c1ea35a82256345000bf2c73ded718d77773bc27a71ecce28f7d",
        48,
    ),
    (
        "candidate_synthesis_cli.py",
        "3ec9fd0afc25e93553998815f9a4c9a4dc8f308cb94d0c7e65c5eb23411a14d3",
        8432,
    ),
    (
        "cli.py",
        "740a68ef179d050731146f49da9a2144ec503b0d1e7de6e5ab11c8f883ac23fa",
        56724,
    ),
    (
        "compiler.py",
        "1dfc4342ddd929acdc6af7740525473865153145b6edce569ace7d364cbd6982",
        544,
    ),
    (
        "engine/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "engine/candidate_authority.py",
        "b969087a7e1ba768163ff5db4146fb829d39bb336f03b939a7505b64b1617c40",
        21381,
    ),
    (
        "engine/canonical.py",
        "a56d30c5b7f40bdb209889e41c53f793d76784db50ea1329e5c3457cb82de6e7",
        4235,
    ),
    (
        "engine/compiler.py",
        "d472def7518e9de144d45f932941f9dbe9f1defd5ded25d4a0e89e78319c03c4",
        59084,
    ),
    (
        "engine/errors.py",
        "6dfbd9b146623bef21fbe02aedf602768b725819a3f1e11370c2ce2e32c794c4",
        3646,
    ),
    (
        "engine/failures.py",
        "cc7ac00be2face5c6956ceebfe88ef33f6ea91621e8aa5b4379590f0755d390b",
        3172,
    ),
    (
        "engine/incremental.py",
        "762256e605defb5a544b162c777c61ad2c2db60824358c539d8a227845599a73",
        7132,
    ),
    (
        "engine/loader.py",
        "0002c5a2e2886d1aae78f046907198db115a277555d5651a8838dc1c449cc940",
        1013,
    ),
    (
        "engine/models.py",
        "16a5956bbe72544b35e6c75c3677ec78299bc821e861b5577f9754e2da90d88f",
        3535,
    ),
    (
        "engine/owned_regions.py",
        "96eb1965f087f1fafcaa541b02706c2b88c61789a369673dde9e1012eeeeff64",
        3299,
    ),
    (
        "engine/receipts.py",
        "a75b6458302acf8ce937dd6cf664f220be667810508ba2dbf46e08346009ce83",
        3538,
    ),
    (
        "engine/registry.py",
        "71aecb1cc401daafecc427f08c53c338ca8d8e0d3ef5d0050ada6f6811b550bd",
        38401,
    ),
    (
        "engine/schema_grammar_projection.py",
        "ad4c337ca0d8223e06fd699b706770842654654f5dffcfcc4225e7a8a42a7038",
        33128,
    ),
    (
        "engine/selectors.py",
        "648042603b10bf8bf33cc51e7b0ea7015278dd2d048247f975f00aa2382706af",
        9608,
    ),
    (
        "engine/stages.py",
        "d71c844d967dede129f38368a87123037d159e656e115efd8fa9dba584ec2f1b",
        32137,
    ),
    (
        "experimental/__init__.py",
        "1d159de1c514d43e761fee0bb46d891c8fd4488f999f25ff97b806c336bb76c5",
        78,
    ),
    (
        "experimental/grammar_projection.py",
        "2945e8a648afa003f6846151b1ce29218c4a3e010101dd5317bb567e5c50ab7c",
        495,
    ),
    (
        "ir/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "ir/dependency.py",
        "c191c8df54e8a56141e1990c7dbef038f1f915d26d602e8d9a7621c01222c26d",
        1859,
    ),
    (
        "ir/models.py",
        "a632c4b32a258dff72aaba5e7b2ed23a690badf46cf0f28a7b8b5767c0c1d1a4",
        591,
    ),
    (
        "passes/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "passes/bind.py",
        "0939963418837116c9a067539db8215a376177f6a6080f352089b9d9b0da4df5",
        4314,
    ),
    (
        "passes/binding_selection.py",
        "b4476fe3c868983de28b88be519360fd7149affb9f2c1b3c11dbaaf7f5ca9b4a",
        4652,
    ),
    (
        "passes/birth_ready.py",
        "7b26495a29e0d1df4c98c9d27f7364bcc34c61d86a2cee8cb157cc87e752d264",
        14903,
    ),
    (
        "passes/birth_requirements.py",
        "274ed2181430a8a44381a24cd3d5e9ca4c099745921502c43870ad6eb8c9cd85",
        7103,
    ),
    (
        "passes/closure.py",
        "4389b7986a3a65a025975ea45ce7fd83567cefea11b2c80f27ed2de4b273e85c",
        2774,
    ),
    (
        "passes/common.py",
        "ec67359299f8027894ff6aaf0c684582503161a15e2d1dd52c91bd95866d4cc2",
        302,
    ),
    (
        "passes/conformance.py",
        "4fa012af5a710a81a4c7d178374f5b8dfeb572fcb93e288f5f83291b71f32d26",
        5888,
    ),
    (
        "passes/conformance_ir.py",
        "07e2e259348ccf172234fedf39b5fccefc3e1edc1352139ca6280c25b3cbccd3",
        19856,
    ),
    (
        "passes/declared_selection.py",
        "df6505d50a417c4c97947f08a610bf321f9cf5d8a902f94c25f190e0c4fccc2b",
        12868,
    ),
    (
        "passes/declared_sources.py",
        "de0e06c72d3f128b17a5edea4467e8f7762ce0621a2e27a8cf49824ca9bed297",
        10188,
    ),
    (
        "passes/dependency.py",
        "6ba5b435b98bd498d4b8601648007dea4c66131fcf85bb70a48e655ba7324ace",
        476,
    ),
    (
        "passes/distribution_plan.py",
        "8fcc92cf3f7bd082ecf407fd63e189edde0d069be31c587b8bc34915dbfc509c",
        14808,
    ),
    (
        "passes/driver_factory.py",
        "169ccf6b537ad4546574cd3d2ff690bcbd79f72b5559039cc031a832aa3598ec",
        8886,
    ),
    (
        "passes/equivalence.py",
        "292c50fa0bdf6814316b7c208ef59ffa2acbf2f149a1d791273e7157413429d8",
        7648,
    ),
    (
        "passes/expand.py",
        "e8ed93d8d8ca991a8c6d908152d632c5ba78c3fc09510ee4e829f925a93a8246",
        2769,
    ),
    (
        "passes/fixture_ir.py",
        "c68b79dde166eb980e18716719dd5c624d2aa240603985b250e8ee166549a387",
        41112,
    ),
    (
        "passes/fixture_lowering.py",
        "c6ea39f0b2f1ac0c13331a2a8f604ff9cfe3c057c06f8487dd27aa505441da3f",
        25806,
    ),
    (
        "passes/harness_roots.py",
        "74fec60fea767aa935f5381cdd1709d345e0cb39040243a6ede083a2682638bb",
        8327,
    ),
    (
        "passes/harness_surface.py",
        "ee03799ddb856d3bbf96b2d16927c8cfc3ca0613386fe3136aadcfb3e0b7b689",
        9555,
    ),
    (
        "passes/implementation.py",
        "4ef617c29afe7270035d9bdbe2b65dc7f1528ec4c7391360ea92311fa4fabb2b",
        66320,
    ),
    (
        "passes/lower.py",
        "f02434d2b92b187f82371c894128f3313fc1bdd12284f6401480787fe07028ee",
        2407,
    ),
    (
        "passes/node_birth.py",
        "0cb97baf52fcc73e51360471f66935d5d59f72af4797600c2cd5c9da1fef5d0d",
        52215,
    ),
    (
        "passes/node_deploy.py",
        "6202f5f9244763e28bc67cf9108c3c6f6c698da571a205c37f46038d85fd8a13",
        28564,
    ),
    (
        "passes/node_distribution.py",
        "a798ec157e0bb65431cb0be789eb139ead85d03723d346e4133791cbb9e5791a",
        12869,
    ),
    (
        "passes/node_docs.py",
        "5369155b0d9023a8efa97ef811b2778b56b8bbfdf896b33d767cb78f1ee32cc6",
        37316,
    ),
    (
        "passes/normalize.py",
        "d28a01bc03ebeffc7e062f50a903e688d7605f21605ffb5ab7d3d0d40853f14a",
        151,
    ),
    (
        "passes/obligation_binding_satisfaction.py",
        "8707102967fac468a56a6c63fe7d5fa1721138c0fb399d90340bb059bf3d14fb",
        17052,
    ),
    (
        "passes/observe.py",
        "70adfbd31a73a5fc19785063a0a234b53d7251444afa6c0e71bbea70ab6da725",
        8383,
    ),
    (
        "passes/operator_source.py",
        "d241aa94454da220eac33194556ae678df0261ceb8da1bf60f0d502c98122ade",
        2980,
    ),
    (
        "passes/packaging.py",
        "cebf1c6e5aee02ea8877be09624c78e24929cb578050ea470947c7a12b16a662",
        17809,
    ),
    (
        "passes/parse.py",
        "65de2e8b29ff25a1dac81ed07bc985dadf4b1c637b47283e0511c3cf6623199c",
        405,
    ),
    (
        "passes/pattern_port_obligations.py",
        "7d636e63d5f88043bf3f15ddb6aa53de1f3d5127f2081ef11f64454bfeceeac7",
        26658,
    ),
    (
        "passes/payload_validation.py",
        "7c09efbf20e64dfc8a2d0a76c51517fa5065eab0208695d3de300abd1e09a695",
        17548,
    ),
    (
        "passes/plan.py",
        "02ed2cbf40640365b88191c0c3a8111fe35f3092fdb1d791957ed1817a55374c",
        1362,
    ),
    (
        "passes/projection.py",
        "4145c279ed4707de3a41b62d64d9950c162aa2e331b31b96c7afa0e280355b24",
        96827,
    ),
    (
        "passes/provider_compatibility.py",
        "1e35b89bb376c5cead92d28994ca7315fada9f30eac145a11e74f771fd6ad7ed",
        21383,
    ),
    (
        "passes/pytest_suite.py",
        "aff54b8c76f5d0022108824f6effc491b956e7b1e2de3f3ee8fad2e98f92709f",
        22303,
    ),
    (
        "passes/python_node.py",
        "a92394522abed8e6836448e8900c42bc6339cf76a4037fd23b9c3d02c3570ca1",
        42077,
    ),
    (
        "passes/realization_closure.py",
        "1f81197c004736aec3221325438f79b1561451f3aa18656c9947ff0c16107432",
        17069,
    ),
    (
        "passes/reference.py",
        "bbc2d04286a9b0c0f38f0d9f63dfccc86ae891986da9c9647673b4bc9d8a6d9f",
        140,
    ),
    (
        "passes/render.py",
        "564d2ba72da70962b0315699e145385d491d4e9daed8cbddd32613e27196587b",
        3286,
    ),
    (
        "passes/repository_operations.py",
        "ae3045ac1228676cf6b52a97140be29415f712588e971dc6ce507194e4576bee",
        16202,
    ),
    (
        "passes/repository_projection.py",
        "e5382d72037307b0e89df4b10195fe4bc3da05155cc7c5b61c7fe19890134d49",
        9632,
    ),
    (
        "passes/resolve.py",
        "4a72705084df030d4d1ba61436e3daf7ae07595be26736fcf5b8b1277aadb53e",
        15412,
    ),
    (
        "passes/schema_candidate_dispatch.py",
        "a29f91ccde986953bf07bfc9c203516c6f8302fbdc5a67780cc9f6b8f3b9d069",
        9008,
    ),
    (
        "passes/schema_candidate_synthesis.py",
        "db742ba3032932a7fa8b2f36096df203f2837388bcf474d62fcae92edc6c422c",
        33497,
    ),
    (
        "passes/schema_candidate_v2.py",
        "2bcd787721a418d1f4cc12d6f94c6cd522fd1e660445036c24a5ae87324d5860",
        23421,
    ),
    (
        "passes/schema_capabilities.py",
        "06224b72f907120e03756c65471d4fbd7b0d4bd45af7f42ee028e05361e5a6f0",
        10558,
    ),
    (
        "passes/schema_derivation.py",
        "a782157d5b99e13dc90c699cb4b4155ff064938b7d0962c7b74e79986d1fde84",
        8485,
    ),
    (
        "passes/schema_synthesis.py",
        "9ee9db937f769efb1c41f0fe15787fb35facf60ac0d1495bbed2326e3970d30e",
        18785,
    ),
    (
        "passes/schema_synthesis_binding.py",
        "e8a03bb52db0c5d30733730393ed0912c3e1746e9c3e009ffab993d266a880a6",
        32607,
    ),
    (
        "passes/semantic_ir.py",
        "c7b97d0cf7d053d859aa996dd61964add9f1d0c6909332596296510c0e17c9ce",
        857,
    ),
    (
        "passes/structural.py",
        "4a88ce4e0c9a399e789666d5fbf35ed1746893867bfdaa9e7959569914d78b50",
        1442,
    ),
    (
        "passes/templated_text.py",
        "6da27f4407a4ee0e3c6081e6ac6fd56dbf02516ffd211e469cbdfedef55ae21d",
        10046,
    ),
    (
        "passes/typecheck.py",
        "906f9a8bad1a9632ccd778ac5e4941713fbb0543cdeb5c578a0facb49773dce0",
        509,
    ),
    (
        "passes/validate.py",
        "151fbc378d51a2a28f42d2494dcc1f8312c3d984e17dcfa1723a361508bed6e4",
        17165,
    ),
    (
        "product/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "product/birth_closure.py",
        "bf13a38c1123d4ec79b727938fa98170504b1ad3e5dd0933e974a1be3de9e6c4",
        27029,
    ),
    (
        "product/compiler.py",
        "431db3649bab71b6dc3ad4540a75c906fa050987161333fadd156a074096b0d6",
        185364,
    ),
    (
        "product/rehearsal.py",
        "7d18f38e6f951fdce9cab7eb59e75493ed006090aa2ad2bbc51163316149caa9",
        24553,
    ),
    (
        "repo_contracts.py",
        "4f284278ca4f955a4c8c365815a724f006f3ba152150cccde89b3c219da65d54",
        10028,
    ),
    (
        "resources/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "resources/bindings.yaml",
        "a26316332703c4761ba5cc406c76fc5be337930f1e02bbd66d00ec6f421a0731",
        7187,
    ),
    (
        "resources/conformance/BINDING.yaml",
        "269777cef2a884d14ba6e335d0cdc3c45c5e99d02be938d838eb027713c31761",
        1952,
    ),
    (
        "resources/conformance/conformance_ir.schema.yaml",
        "d944cd322867327198671abc6ff302d132929d2f9fde56f21fe49816b207a8d6",
        8729,
    ),
    (
        "resources/conformance/fixture_ir.schema.yaml",
        "8d9443ba1222171c06464af7279081e19f79be5e0ce2e172e22c08e18dff4a14",
        24060,
    ),
    (
        "resources/conformance/harness_surface.schema.yaml",
        "e7182acefd2d28b25bf057b70a3c034c3be5bff22c86bc0ca919d5737a0efe7b",
        4449,
    ),
    (
        "resources/l9_deploy/deployment-profile.v2.schema.json",
        "e69f7146a8035b9e8e000f4cb41726ebd8c9b218f99d66feb947f90662d4d14f",
        13008,
    ),
    (
        "resources/l9_deploy/health-probe.v1.schema.json",
        "72d94cccb68a23c5bb48e6e5e13c7553a01109334847fde471890ff0e6b20900",
        2448,
    ),
    (
        "resources/workflow_spec.schema.yaml",
        "547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644",
        1667,
    ),
    (
        "selfhost/__init__.py",
        "d364a44a759cfe3d2b767f94b47a7445c5d61c867725012cd0c4986b5c8ae919",
        46,
    ),
    (
        "selfhost/reconcile.py",
        "4a8b5e94f4fab84d62bef082b1bcc258d01e4ef2f111548a37a74506b0f94bf7",
        13154,
    ),
)


def _digest_from_manifest(rows) -> str:
    lines = "".join(f"{path}\0{sha}\0{size}\n" for path, sha, size in rows)
    return "sha256:" + hashlib.sha256(lines.encode("utf-8")).hexdigest()


def test_pin_manifest_is_the_v0_19_0_package_and_in_code_unit_order() -> None:
    paths = [path for path, _, _ in PIN_MANIFEST]
    assert len(paths) == 98
    assert len(set(paths)) == 98
    assert paths == sorted(paths, key=package_digest.code_unit_key)
    assert not any(package_digest.is_package_noise(path) for path in paths)


def test_pinned_value_at_9294e4ef() -> None:
    assert _digest_from_manifest(PIN_MANIFEST) == PIN_DIGEST
    assert PIN_DIGEST != PIN_DIGEST_LOCALE_COMPARE


def test_pin_manifest_contains_the_underscore_dot_pairs_in_code_unit_order() -> None:
    paths = [path for path, _, _ in PIN_MANIFEST]
    for short, long in (
        ("passes/conformance.py", "passes/conformance_ir.py"),
        ("passes/schema_synthesis.py", "passes/schema_synthesis_binding.py"),
    ):
        assert paths.index(short) < paths.index(long)


def test_underscore_vs_dot_order_matches_the_javascript_port() -> None:
    entries = [
        ("passes/conformance_ir.py", b"B = 2\n"),
        ("passes/conformance.py", b"A = 1\n"),
        ("passes/__pycache__/conformance.cpython-312.pyc", b"x"),
    ]
    report = package_digest.digest_entries(entries)
    # Both values from the JavaScript port of hashing.ts digestDirectory over these exact files.
    assert report["digest"] == (
        "sha256:91ca4017b49d41be989bbc88653ca2c0a7d9c5a7f4db308b498aa73e634af99e"
    )
    assert report["digest"] != (
        "sha256:47faa888a993b6ec499e045cb80716aca01a150aeb6f9af1b210b98ab33a5c20"
    )  # localeCompare order
    assert report["files"] == 2
    assert report["bytes"] == 12


@pytest.mark.parametrize(
    "path, noise",
    [
        ("__pycache__/x.cpython-312.pyc", True),
        ("passes/__pycache__/notes.txt", True),
        ("engine/stale.pyc", True),
        ("engine/pycache_notes.py", False),
        ("resources/x.pyc.yaml", False),
    ],
)
def test_noise_rule_is_website_bots(path: str, noise: bool) -> None:
    assert package_digest.is_package_noise(path) is noise


def test_same_commit_same_digest_from_git_archive() -> None:
    first = package_digest.package_digest(_ROOT, "HEAD")
    second = package_digest.package_digest(_ROOT, "HEAD")
    assert first == second
    assert first["commit"] == package_digest.resolve_commit(_ROOT, "HEAD")
    assert first["order"] == "code_unit"
    entries = package_digest.tree_entries(_ROOT, first["commit"])
    rows = sorted(
        (
            (path, hashlib.sha256(content).hexdigest(), len(content))
            for path, content in entries
        ),
        key=lambda row: package_digest.code_unit_key(row[0]),
    )
    assert first["digest"] == _digest_from_manifest(rows)
    assert first["files"] == len(rows)


def test_cli_prints_the_report_and_refuses_an_unknown_commit() -> None:
    tool = _ROOT / "tools" / "package_digest.py"
    ok = subprocess.run(
        [sys.executable, str(tool), "--repo", str(_ROOT), "--commit", "HEAD"],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stderr
    assert '"schema": "l9.semantic-compiler.package-digest/v1"' in ok.stdout
    bad = subprocess.run(
        [sys.executable, str(tool), "--repo", str(_ROOT), "--commit", "0" * 40],
        capture_output=True,
        text=True,
    )
    assert bad.returncode == 2
    assert "package-digest:" in bad.stderr


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_a_symbolic_link_in_the_package_is_refused(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    package = repo / "src" / "l9_semantic_compiler"
    package.mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"")
    (package / "alias.py").symlink_to("__init__.py")
    _git(repo, "init", "-q")
    _git(repo, "add", "src")
    _git(
        repo,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "-q",
        "-m",
        "fixture",
    )
    with pytest.raises(package_digest.PackageDigestError, match="symbolic links"):
        package_digest.package_digest(repo, "HEAD")


def test_local_export_attributes_cannot_change_the_digest(tmp_path: Path) -> None:
    """Review finding on #216: ``git archive`` honours ``$GIT_DIR/info/attributes``.

    The override must provably bite on ``git archive`` (control) and leave the digest unchanged.
    """
    repo = tmp_path / "repo"
    package = repo / "src" / "l9_semantic_compiler"
    package.mkdir(parents=True)
    (package / "__init__.py").write_bytes(b"VERSION = 1\n")
    (package / "critical.py").write_bytes(b"CRITICAL = True\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "src")
    _git(
        repo,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "-q",
        "-m",
        "fixture",
    )
    before = package_digest.package_digest(repo, "HEAD")
    info = repo / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "attributes").write_text(
        "src/l9_semantic_compiler/critical.py export-ignore\n"
    )
    archived = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", "HEAD", "--", "src"],
        check=True,
        capture_output=True,
    ).stdout
    assert (
        b"critical.py" not in archived
    )  # the override drops the file from git archive
    after = package_digest.package_digest(repo, "HEAD")
    assert after == before
    assert after["files"] == 2


def test_release_declaration_attests_exactly_this_package() -> None:
    """L8-PKGDIGEST-WIRE (MC-A460): Core's release engine (l9-ci-core ``tools/l9_release``,
    #638 at f10c68f3) attests the tree named by ``.l9/release.json`` ``package_digest_path``. It
    must be the path this tool digests, or the published ``package_digest`` would describe
    another tree.
    """
    declaration = json.loads((_ROOT / ".l9" / "release.json").read_text())
    assert declaration["package_digest_path"] == package_digest.PACKAGE_PATH


def test_package_paths_are_ascii_so_utf8_and_code_unit_orders_agree() -> None:
    """Core's ``.package-tree`` sorts paths in UTF-8 byte order, and this tool (Website-Bot's
    ``comparePaths``) sorts in UTF-16 code-unit order. The two orders differ only for characters
    outside the Basic Multilingual Plane. Every package path being ASCII keeps them identical,
    so the release's ``package_digest`` equals this tool's digest at the same commit.
    """
    commit = package_digest.resolve_commit(_ROOT, "HEAD")
    paths = [path for path, _ in package_digest.tree_entries(_ROOT, commit)]
    assert paths
    assert all(path.isascii() for path in paths)
    assert sorted(paths, key=lambda p: p.encode("utf-8")) == sorted(
        paths, key=package_digest.code_unit_key
    )
