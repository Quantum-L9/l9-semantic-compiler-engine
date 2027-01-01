"""Compiled packages a product composes with (docs/adr/0023).

A product that needs another product's capability used to say so and nothing more: the compiler only
checked that ``relationships.products`` is a list. Here the need is resolved against what the provider's
own package manifest attests (``evidence/artifact-manifest.yaml``, already verified by the caller), with
the declarations both products already have. Nothing new is declared and nothing is assumed:

==============================================  ================================================
the consumer declares                           the provider's package manifest must state
==============================================  ================================================
``relationships.products[].product_ref``        ``product_ref``
``relationships.products[].relation``           nothing: a relation that is no local use refuses it
``capabilities.requires[].capability_ref``      a public surface of that capability
``capabilities.requires[].contract_refs``       a public surface under each of those contracts
``packaging.runtime_dependencies``              that distribution at exactly that version
its own authority revision                      the same revision, admitted
==============================================  ================================================

Packages that each fit can still not fit together (docs/adr/0042). Such compositions are refused: two
packages under one import name or one distribution name, two builds of one package below the product, and two
packages that provide one required contract while no declaration says which one is meant.

The result is one record per package. It carries the digest of the provider's manifest, which attests
every generated file, so a provider that changes in any byte changes its consumer's manifest.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    RevisionMismatch,
    SemanticCompilerError,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from ..engine.loader import load_document
from ..passes.adapter_composition import COMPOSITION
from .distribution_version import same_version

_MANIFEST = "evidence/artifact-manifest.yaml"

# The relations of ``vocabulary.yaml#terms.product_relationship`` that are no local use of the named product.
# ``integrate``, no relation and any other word leave it open, and what is open is not refused.
_NO_LOCAL_USE = (
    "invoke",  # "Remote capability consumption of an independently running product."
    # "Declaration that a product exposes a capability or contract intended for another product or product family."
    "provide_to",
)

# What the output says where a document leaves a field out.
_NOT_STATED = "not_stated"
# And where the catalog that states it could not be read.
_NOT_READABLE = "not_readable"

_EXACT = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^\s;,*]+)\s*")


def _entries(document: Mapping[str, Any], section: str, group: str) -> list[dict]:
    values = (document.get(section) or {}).get(group) or []
    return (
        [v for v in values if isinstance(v, dict)] if isinstance(values, list) else []
    )


def _distribution(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _refuse(
    error: type[SemanticCompilerError], problem: str, provider: Any, **facts: Any
) -> SemanticCompilerError:
    return error(
        "a consumed package does not satisfy what the product declares of it",
        diagnostics={"problem": problem, "product_ref": provider, **facts},
    )


def _relations(topology: Mapping[str, Any], provider: Any) -> list[Any]:
    """The relation of every entry that names *provider*, in their order; None where one states none."""
    return [
        entry.get("relation")
        for entry in _entries(topology, "relationships", "products")
        if entry.get("product_ref") == provider
    ]


def _coordinates(package: Mapping[str, Any]) -> tuple[str, str]:
    fields = package["emission"]["installable_artifact"]["fields"]
    return fields["package_identity"]["value"], fields["version_declaration"]["value"]


def _resolved(
    package: Mapping[str, Any],
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    authority_revision: Any,
) -> dict[str, Any]:
    provider = package["product_ref"]
    if package["binding_admission"] != "admitted":
        raise _refuse(
            UnsatisfiedPrecondition,
            "package_is_pending_admission",
            provider,
            binding_admission=package["binding_admission"],
        )
    if "import_package" not in package["emission"]:
        raise _refuse(
            UnsatisfiedPrecondition, "product_is_not_an_import_package", provider
        )
    if package["authority_revision"] != authority_revision:
        raise _refuse(
            RevisionMismatch,
            "package_was_compiled_at_another_authority_revision",
            provider,
            package=package["authority_revision"],
            product=authority_revision,
        )
    related = {
        e.get("product_ref") for e in _entries(topology, "relationships", "products")
    }
    if provider not in related:
        raise _refuse(
            UnresolvedReference,
            "product_is_not_in_relationships_products",
            provider,
            declared=sorted(map(str, related)),
        )
    relations = _relations(topology, provider)
    if all(relation in _NO_LOCAL_USE for relation in relations):
        raise _refuse(
            UnsatisfiedPrecondition,
            "relation_is_no_local_use_of_the_product",
            provider,
            relations=relations,
        )
    offered: dict[str, dict[str, dict]] = {}
    for surface in package["emission"]["public_programmatic_surfaces"]:
        contracts = offered.setdefault(surface["capability_ref"], {})
        contracts[surface["contract_ref"]] = surface
    generated = {
        g["surface"]: g for g in package["emission"].get("generated_behavior") or []
    }
    capabilities = []
    for need in _entries(topology, "capabilities", "requires"):
        held = offered.get(str(need.get("capability_ref")))
        if held is None:
            continue
        named = need.get("contract_refs")
        if not isinstance(named, list) or not named:
            # Without its contracts a requirement would accept any later revision of them.
            raise _refuse(
                UnresolvedReference,
                "required_capability_names_no_contract",
                provider,
                capability_ref=need["capability_ref"],
                offered=sorted(held),
            )
        missing = sorted(set(map(str, named)) - set(held))
        if missing:
            raise _refuse(
                UnresolvedReference,
                "package_does_not_offer_a_required_contract",
                provider,
                capability_ref=need["capability_ref"],
                missing=missing,
                offered=sorted(held),
            )
        surfaces = []
        for ref in sorted(set(named)):
            surface = held[ref]["id"]
            behavior = generated.get(surface) or {}
            surfaces.append(
                {
                    "surface": surface,
                    "contract_ref": ref,
                    "behavior_contract_ref": behavior.get("behavior_contract_ref"),
                    "behavior_contract_digest": behavior.get(
                        "behavior_contract_digest"
                    ),
                    "exported_as": behavior.get("exported_as"),
                }
            )
        capabilities.append(
            {"capability_ref": need["capability_ref"], "surfaces": surfaces}
        )
    if not capabilities:
        raise _refuse(
            UnresolvedReference,
            "package_provides_no_required_capability",
            provider,
            offered=sorted(offered),
        )
    name, version = _coordinates(package)
    declared = (repository.get("packaging") or {}).get("runtime_dependencies") or []
    pins = {
        _distribution(m[1]): m[2]
        for m in (_EXACT.fullmatch(str(d)) for d in declared)
        if m
    }
    if not same_version(pins.get(_distribution(name), ""), version):
        raise _refuse(
            UnsatisfiedPrecondition,
            "runtime_dependencies_do_not_pin_the_package",
            provider,
            required=f"{name}=={version}",
            declared=list(declared),
        )
    return {
        "product_ref": provider,
        "manifest_schema": package["schema"],
        "manifest_digest": digest(package),
        "distribution": {"name": name, "version": version},
        "import_package": package["emission"]["import_package"],
        "capabilities": capabilities,
    }


def needs_another_package(provider: str, need: Mapping[str, Any]) -> dict[str, str]:
    """The refusal of a consumed package that was compiled against a package this product does not consume."""
    return {
        "stage": "package",
        "code": "consumed_package_needs_another_package",
        "field": f"--consumed-package {provider}",
        "detail": f"it was compiled against {need['product_ref']} at {need['manifest_digest']}, and "
        "this product does not consume that package under the same record",
    }


def _one_name_each(records: Sequence[Mapping[str, Any]]) -> None:
    """No two packages share an import name or a distribution name.

    Which of two modules runs under one import name depends on the order of the path. Of two packages under one
    distribution name an installer installs one, and one pin of the product stands for both.
    """
    imports = {r["product_ref"]: r["import_package"] for r in records}
    distributions = {
        r["product_ref"]: _distribution(r["distribution"]["name"]) for r in records
    }
    for names, key, told in (
        (imports, "import_package", "imported as"),
        (distributions, "distribution", "distributed as"),
    ):
        held: dict[str, str] = {}
        for provider, name in names.items():
            other = held.setdefault(name, provider)
            if other != provider:
                raise UnsatisfiedPrecondition(
                    f"{other} and {provider} are both {told} {name}",
                    diagnostics={
                        "problem": f"two_packages_have_one_{key.replace('_package', '')}_name",
                        key: name,
                        "product_refs": [other, provider],
                    },
                )


def _one_build_each(
    packages: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]]
) -> None:
    """Every branch below the product was compiled against the same build of a package they share.

    Read from what the given manifests record, so a package that is not given at all is no refusal here: the
    closure needs it and says so.
    """
    # product_ref -> manifest digest -> (its version, who brought it)
    builds: dict[str, dict[str, tuple[str, list[str]]]] = {}

    def brought(record: Mapping[str, Any], by: str) -> None:
        held = builds.setdefault(record["product_ref"], {})
        version = record["distribution"]["version"]
        held.setdefault(record["manifest_digest"], (version, []))[1].append(by)

    needs = [
        (package["product_ref"], need)
        for package in packages
        for need in package.get("consumed_packages") or []
    ]
    for record in records:
        brought(record, "--consumed-package")
    for provider, need in needs:
        brought(need, provider)
    given = {record["product_ref"]: record["manifest_digest"] for record in records}
    for shared, held in sorted(builds.items()):
        if len(held) == 1:
            continue
        found = [
            {"manifest_digest": key, "version": version, "brought_by": by}
            for key, (version, by) in sorted(held.items())
        ]
        told = "; ".join(
            f"{b['manifest_digest']} ({b['version']}) by {', '.join(b['brought_by'])}"
            for b in found
        )
        raise RevisionMismatch(
            f"{shared} is composed in {len(found)} builds: {told}",
            diagnostics={
                "problem": "one_package_is_composed_in_two_builds",
                "product_ref": shared,
                "builds": found,
                "refusals": [
                    needs_another_package(provider, need)
                    for provider, need in needs
                    if need["product_ref"] == shared
                    and need["manifest_digest"] != given.get(shared)
                ],
            },
        )


# surface -> (capability, contract)
Offer = Mapping[str, tuple[str, str]]


@dataclass(frozen=True)
class _Claimant:
    """A product that provides a capability, and the surfaces of its package.

    A record keeps one surface for each contract, so *surfaces* are all of them only when the manifest was given.
    """

    surfaces: Offer
    complete: bool


def _offers(packages: Iterable[Mapping[str, Any]]) -> dict[str, Offer]:
    """What each package offers, by the digest a record names its manifest with."""
    return {
        digest(package): {
            s["id"]: (s["capability_ref"], s["contract_ref"])
            for s in package["emission"]["public_programmatic_surfaces"]
        }
        for package in packages
    }


def _claimant(record: Mapping[str, Any], offers: Mapping[str, Offer]) -> _Claimant:
    if (offer := offers.get(record["manifest_digest"])) is not None:
        return _Claimant(offer, True)
    kept = {
        surface["surface"]: (held["capability_ref"], surface["contract_ref"])
        for held in record["capabilities"]
        for surface in held["surfaces"]
    }
    return _Claimant(kept, False)


def _texts(value: Any) -> set[str]:
    return (
        {v for v in value if isinstance(v, str)} if isinstance(value, list) else set()
    )


def _composed_providers(
    topology: Mapping[str, Any],
    capability: str,
    contracts: set[str],
    claimants: Mapping[str, _Claimant],
) -> set[str]:
    """The products the outbound adapters name for *capability*; none when they leave one of *contracts* open.

    An adapter names a product only in its ``composition``. One that states the capability or its contract and has no
    composition is the product's own source, and what that calls is declared nowhere. A composed surface that a
    record does not keep still names its product: which contract it has is unknown, so it counts for each of them.
    """
    named: dict[str, set[str]] = {contract: set() for contract in contracts}
    ports = _entries(topology, "ports", "outbound")
    for adapter in _entries(topology, "adapters", "outbound"):
        composition = adapter.get(COMPOSITION)
        if composition is None:
            link = adapter.get("realizes_port") or adapter.get("port_ref")
            for entry in (adapter, *(p for p in ports if p.get("port_ref") == link)):
                if entry.get("capability_ref") == capability or (
                    contracts & _texts(entry.get("contract_refs"))
                ):
                    return set()
            continue
        if not isinstance(composition, Mapping):
            return set()
        product = str(composition.get("product_ref"))
        if (claimant := claimants.get(product)) is None:
            continue
        operations = composition.get("operations")
        for operation in operations if isinstance(operations, list) else []:
            surface = (
                operation.get("surface") if isinstance(operation, Mapping) else None
            )
            offered, contract = claimant.surfaces.get(str(surface), (None, None))
            if offered is None and not claimant.complete:
                for products in named.values():
                    products.add(product)
            elif offered == capability and contract in named:
                named[contract].add(product)
    return set().union(*named.values()) if all(named.values()) else set()


def _provider(
    topology: Mapping[str, Any],
    capability: Any,
    consumed: Sequence[Mapping[str, Any]],
    offers: Mapping[str, Offer],
) -> str | None:
    """The one product that provides *capability*, or None; refused when several do and none is meant."""
    claimants: dict[str, _Claimant] = {}
    # Of every entry that requires the capability: each package offers all of them, or it was refused.
    required: set[str] = set()
    for record in consumed:
        for held in record["capabilities"]:
            if held["capability_ref"] == capability:
                claimants[record["product_ref"]] = _claimant(record, offers)
                required.update(s["contract_ref"] for s in held["surfaces"])
    if len(claimants) < 2:
        return next(iter(claimants), None)
    named = _composed_providers(topology, capability, required, claimants)
    if len(named) == 1:
        return named.pop()
    products, contracts = sorted(claimants), sorted(required)
    raise AmbiguousSemantics(
        f"{' and '.join(products)} each provide {', '.join(contracts)}, and nothing the product declares says "
        "which one is meant",
        diagnostics={
            "problem": "two_packages_provide_one_contract",
            "capability_ref": capability,
            "contract_refs": contracts,
            "product_refs": products,
        },
    )


def resolve_consumed_packages(
    packages: Iterable[Mapping[str, Any]],
    *,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    authority_revision: Any,
) -> list[dict[str, Any]]:
    """One record per verified package manifest, in product order; refuses the first that does not fit.

    The order *packages* are given in decides nothing, a refusal included.
    """
    packages = sorted(packages, key=lambda p: (str(p["product_ref"]), digest(p)))
    records = [_resolved(p, topology, repository, authority_revision) for p in packages]
    names = [record["product_ref"] for record in records]
    for name in names:
        if names.count(name) > 1:
            raise _refuse(UnsatisfiedPrecondition, "package_is_given_twice", name)
    _one_name_each(records)
    _one_build_each(packages, records)
    _provided(topology, records, _offers(packages))
    return records


def _provided(
    topology: Mapping[str, Any],
    consumed: Sequence[Mapping[str, Any]],
    offers: Mapping[str, Offer],
) -> list[dict[str, Any]]:
    requires = (topology.get("capabilities") or {}).get("requires") or []
    refs = [e.get("capability_ref") if isinstance(e, dict) else e for e in requires]
    return [
        {
            "capability_ref": r,
            "provided_by": _provider(topology, r, consumed, offers),
        }
        for r in refs
    ]


def _kind(binding: Mapping[str, Any] | None) -> str | None:
    """The one product kind the catalog entry *binding* applies to; None for no entry, no kind or several."""
    applies = (binding or {}).get("applies_to")
    kinds = applies.get("product_kind") if isinstance(applies, Mapping) else None
    kinds = kinds if isinstance(kinds, list) else [kinds]
    return kinds[0] if len(kinds) == 1 and isinstance(kinds[0], str) else None


def consumed_products(
    topology: Mapping[str, Any],
    consumed: Sequence[Mapping[str, Any]],
    packages: Iterable[Any],
    binding: Callable[[Any], Mapping[str, Any] | None],
) -> list[dict[str, Any]]:
    """What each consumed product is to this one, for the reader of a command's output; never written to a file.

    *consumed* are the records of an accepted build of *topology* and *packages* the directories they are of. A
    package names its target binding and not its kind, so the kind is the one *binding*, the entry of the pinned
    catalog, applies to. ``kind_from`` says so. What nothing states is said to be not stated, and a catalog that
    *binding* could not read is said to be not readable: the build is accepted by now, and this refuses nothing.
    """
    manifests = {digest(m): m for m in _manifests(packages)}
    told = []
    for record in consumed:
        target = manifests.get(record["manifest_digest"], {}).get("target_binding")
        unknown = _NOT_STATED
        try:
            kind = None if target is None else _kind(binding(target))
        except SemanticCompilerError:
            kind, unknown = None, _NOT_READABLE
        relations = _relations(topology, record["product_ref"])
        told.append(
            {
                "product_ref": record["product_ref"],
                "relations": [_NOT_STATED if r is None else r for r in relations],
                "target_binding": target or _NOT_STATED,
                "kind": kind or unknown,
                "kind_from": "target_binding" if kind else unknown,
            }
        )
    return told


def _manifests(packages: Iterable[Any]) -> list[Any]:
    files = [Path(p) / _MANIFEST for p in packages]
    return [load_document(f).document for f in files if f.is_file()]


def _contested(consumed: Sequence[Mapping[str, Any]]) -> bool:
    held = [{c["capability_ref"] for c in r["capabilities"]} for r in consumed]
    return sum(map(len, held)) > len(set().union(*held))


def required_capabilities(
    topology: Mapping[str, Any],
    consumed: Sequence[Mapping[str, Any]],
    packages: Iterable[Any] = (),
) -> list[dict[str, Any]]:
    """Every required capability with the package that provides it, or ``None``: never assumed.

    *consumed* are the records of an accepted build of *topology*: :func:`resolve_consumed_packages` judged them, and
    nothing is judged again here. Two packages that provide one capability are told apart by what the product
    declares, never by their order. *packages* are the directories the records are of; they are read only then.
    Without them the records alone answer: a composed surface that no record keeps names its product, which holds
    because the build was accepted, and what is still open is refused.
    """
    manifests = _manifests(packages) if _contested(consumed) else []
    return _provided(topology, consumed, _offers(manifests))
