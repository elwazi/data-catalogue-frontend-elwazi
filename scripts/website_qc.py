#!/usr/bin/env python3
"""
Website QC: confirm each catalogue surface reads the REDCap variable it should.

Two layers:

  1. Source bindings. The React pages are checked against a contract of
     UI label -> REDCap field name. A label wired to a different field fails.
  2. Catalogue JSON. Those fields must exist on the records the site loads.
     Project fields shown on a dataset (p_acronym, p_title, and the rest of
     the project block) must match the project with the same record_id.
     A blank project acronym filled from the title, which the REDCap pipeline
     does, is accepted.

Usage:
  python scripts/website_qc.py
  python scripts/website_qc.py --json-path public/api/redcap_data.json
  python scripts/website_qc.py --strict

Exit 0 when every check passes. Exit 1 when any check fails.
--strict also fails the run when a warning is reported.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JSON = ROOT / "public" / "api" / "redcap_data.json"
SRC = ROOT / "src"

# Dataset detail "Additional information" labels and the field that gates them.
DATASET_DETAIL_FIELDS = [
    ("Project", "p_acronym"),
    ("Provider", "d_provider"),
    ("Provenance", "d_provenance"),
    ("Experiment Design", "d_exp_design"),
    ("Data Domain", "d_domain"),
    ("Country/ies", "d_countries"),
    ("Version", "d_version"),
    ("Status", "d_status"),
    ("Start Date", "d_date_from"),
    ("End Date", "d_date_to"),
]

# Other dataset-detail slots. Each variable must appear in that component.
DATASET_DETAIL_SECTIONS = [
    ("Description", "DescriptionSection", ["d_description"]),
    ("Tags", "TagsSection", ["p_keywords"]),
    ("Data Use Conditions", "DataUseConditionsSection", ["du_permission"]),
    ("Publications", "datasetPublications", ["dap_pub_doi", "dap_publications_other"]),
    ("Workspace", "WorkspaceSection", ["d_workspace"]),
    ("Access Pathway email", "AccessPathwaySection", ["dap_url_email", "dap_primary_email"]),
    ("Access Pathway repository", "AccessPathwaySection", ["dap_repo_url"]),
    (
        "Supporting documentation",
        "SupportingDocumentationSection",
        ["d_codebook", "d_consent", "d_crfs", "d_protocol_methods", "d_doc_other"],
    ),
]

# Dataset list columns. Project is a custom field, not a TextField source.
DATASET_LIST_SOURCES = [
    ("d_name", "Dataset Name"),
    ("d_domain", "Domain"),
    ("d_provenance", "Provenance"),
    ("d_countries", "Countries"),
    ("d_subjects", "Sample Size"),
    ("du_permission", "Data Use Conditions"),
]

# Access pathway priority, most direct route first. Same order in the
# data provider sort and the list "Get" button.
ACCESS_PATHWAY_FIELDS = [
    "dap_repo_url",
    "dap_url_email",
    "dap_primary_email",
    "dap_other_contact_link",
]

# Fields copied from the project event onto each dataset. The dataset page
# and the project page must show the same value for these.
PROJECT_FIELDS_ON_DATASETS = [
    "p_acronym",
    "p_title",
    "p_description",
    "p_keywords",
    "p_website",
    "p_funding",
    "p_consort_network",
]

# Identity fields that should be filled on a catalogue-ready dataset.
# A blank value is a warning. A missing key is a failure.
DATASET_IDENTITY_FIELDS = ["record_id", "d_name", "d_catalogue_ready"]

# Every variable the pages read. Missing keys on a catalogue-ready dataset fail.
DATASET_VARIABLES = sorted(set(
    [field for _, field in DATASET_DETAIL_FIELDS]
    + [name for _, _, names in DATASET_DETAIL_SECTIONS for name in names]
    + [field for field, _ in DATASET_LIST_SOURCES]
    + ACCESS_PATHWAY_FIELDS
    + PROJECT_FIELDS_ON_DATASETS
    + ["d_catalogue_ready", "record_id"]
))

PROJECT_VARIABLES = [
    "record_id",
    "p_acronym",
    "p_title",
    "p_description",
    "p_keywords",
    "p_website",
    "p_funding",
    "p_consort_network",
]

# i18n labels in src/i18nProvider.ts. These feed React Admin column headers
# and the default (no domain) filter sidebar.
I18N_DATASETS = {
    "d_domain": "Domain",
    "d_name": "Dataset Name",
    "d_status": "Status",
    "d_countries": "Countries",
    "dh_disease_status": "Disease Status",
    "d_provenance": "Provenance",
    "du_permission": "Data Use Conditions",
    "d_subjects": "Sample Size",
    "d_provider": "Project",
    "redcap_data_access_group": "Project",
}
I18N_PROJECTS = {
    "p_acronym": "Acronym",
    "p_description": "Description",
    "p_keywords": "Keyword(s)",
    "p_name": "Name",
    "p_title": "Title",
    "p_website": "Website",
}

# Default dataset sidebar. Labels come from I18N_DATASETS.
DEFAULT_SIDEBAR_COLUMNS = [
    "d_domain",
    "d_countries",
    "redcap_data_access_group",
    "d_provenance",
    "d_status",
    "du_permission",
    "dh_disease_status",
]

# Shared start of every domain sidebar. Later rows differ by domain.
_DOMAIN_SHARED = [
    ("d_countries", "Countries"),
    ("d_provenance", "Provenance"),
    ("du_permission", "Data Use Permission"),
    ("p_consort_network", "Consortium / Network"),
    ("p_acronym", "Project"),
    ("d_status", "Status"),
    ("du_licensing", "License"),
    ("du_modifier", "Data User Modifier"),
]

DOMAIN_SIDEBAR_FILTERS = {
    "Omics": _DOMAIN_SHARED + [
        ("d_subjects", "Sample Size"),
        ("o_subject", "Organism"),
        ("o_type", "Omics Type"),
        ("o_epigenomics_approach", "Epigenomics Approach"),
        ("o_genomic_approach", "Genomics Approach"),
        ("o_metabolomics_approach", "Metabolomics Approach"),
        ("o_metagenomics_approach", "Metagenomics Approach"),
    ],
    "Demographic & Health": _DOMAIN_SHARED + [
        ("d_subjects", "Sample Size"),
        ("dh_demographics", "Demographics"),
        ("dh_anthropometrics", "Anthropometrics"),
        ("dh_vitals", "Vitals"),
        ("dh_disease_status", "Disease Status"),
        ("dh_general_medical", "General Medical History"),
        ("dh_labs", "Laboratory Tests"),
    ],
    "Geospatial": _DOMAIN_SHARED + [
        ("g_var_domain", "Variable Domain"),
        ("g_var_of_interest", "Variable/s of Interest"),
        ("g_spatial_domain", "Spatial Domain"),
        ("g_time_domain", "Time Domain"),
        ("g_temp_resolution", "Temporal Resolution"),
        ("g_product_type", "Product Type"),
        ("g_model_type", "Model Type"),
        ("g_spatial_resolution", "Spatial Type"),
        ("g_monitor_station", "Monitoring Station Type"),
        ("g_collection_type", "Collection Type"),
        ("g_collect_method", "Collection Method"),
    ],
    "Image/Video": _DOMAIN_SHARED + [
        ("i_organism", "Organism"),
        ("i_method", "Imaging Method"),
        ("i_method_medical", "Medical Imaging Method"),
        ("i_type", "Image Type"),
        ("i_organ_system", "Organ System"),
        ("d_subjects", "Sample Size"),
    ],
    "Pathogen": _DOMAIN_SHARED + [
        ("p_target_host", "Target Host"),
        ("p_microorganism", "Microorganism Type"),
        ("p_taxa", "Taxonomic Lineage"),
        ("p_detect_method", "Detection Methods"),
        ("p_phenotype", "Pathogen Phenotypes"),
    ],
}

# Multi-value REDCap fields. The data provider must split these on commas
# or a sidebar click matches the whole string instead of one token.
COMMA_SEPARATED_FIELDS = [
    "d_domain",
    "d_countries",
    "du_permission",
    "dh_disease_status",
    "du_modifier",
    "dh_demographics",
    "dh_anthropometrics",
    "dh_vitals",
    "dh_general_medical",
    "dh_labs",
    "g_var_of_interest",
    "p_detect_method",
    "p_phenotype",
]

SEARCH_DATASET_FIELDS = ["d_name", "d_domain", "d_description", "d_countries"]
SEARCH_PROJECT_FIELDS = ["p_consort_network", "p_title", "p_description", "p_keywords"]

INFO_ITEM_RE = re.compile(
    r"record\.([A-Za-z0-9_]+)\s*\?\s*\(\s*<InfoItem\s+label=\"([^\"]+)\"",
    re.S,
)
COLUMN_PAIR_RE = re.compile(
    r"\{\s*column:\s*'([^']+)',\s*label:\s*'([^']+)'\s*\}"
)
DOMAIN_BLOCK_RE = re.compile(
    r"'((?:Omics|Demographic & Health|Geospatial|Image/Video|Pathogen))':\s*\[(.*?)\],",
    re.S,
)
I18N_PAIR_RE = re.compile(r"""([A-Za-z0-9_]+):\s*['"]([^'"]*)['"]""")
TOP_LEVEL_RE = re.compile(r"\n(?:export )?(?:const|function)\s+")


class Finding(object):
    def __init__(self, status, section, message):
        self.status = status
        self.section = section
        self.message = message


def read_text(path):
    return path.read_text(encoding="utf-8")


def component_body(text, name):
    """Source from a top-level const/function through to the next top-level declaration."""
    match = re.search(
        r"(?:^|\n)(?:export )?(?:const|function)\s+%s\b" % re.escape(name),
        text,
    )
    if not match:
        return ""
    start = match.start()
    nxt = TOP_LEVEL_RE.search(text, match.end())
    end = nxt.start() if nxt else len(text)
    return text[start:end]


def add(findings, status, section, message):
    findings.append(Finding(status, section, message))


def check_dataset_detail(findings, text):
    section = "Dataset page"
    parsed = {}
    for field, label in INFO_ITEM_RE.findall(text):
        parsed.setdefault(label, field)

    expected = dict(DATASET_DETAIL_FIELDS)
    for label, field in expected.items():
        actual = parsed.get(label)
        if actual == field:
            add(findings, "PASS", section, "%s reads %s" % (label, field))
        elif actual is None:
            add(findings, "FAIL", section, "%s is not bound to %s" % (label, field))
        else:
            add(
                findings,
                "FAIL",
                section,
                "%s reads %s; expected %s" % (label, actual, field),
            )

    extras = sorted(set(parsed) - set(expected))
    for label in extras:
        add(
            findings,
            "WARN",
            section,
            "%s reads %s and is not in the QC contract" % (label, parsed[label]),
        )

    link = component_body(text, "ProjectLink")
    if "record.p_acronym" in link and "record.project_id" in link and "record.record_id" not in link:
        add(findings, "PASS", section, "Project link uses p_acronym and the project name id")
    else:
        add(findings, "FAIL", section, "Project link must use p_acronym and project_id, not the record number")

    provenance = component_body(text, "ProvenanceField")
    if "d_provenance" in provenance and "HelpOutline" not in provenance:
        add(findings, "PASS", section, "Provenance reads d_provenance")
    else:
        add(findings, "FAIL", section, "Provenance must read d_provenance only")

    for label, component, fields in DATASET_DETAIL_SECTIONS:
        body = component_body(text, component)
        if not body:
            add(findings, "FAIL", section, "%s component %s was not found" % (label, component))
            continue
        missing = [field for field in fields if field not in body]
        if missing:
            add(
                findings,
                "FAIL",
                section,
                "%s is missing %s" % (label, ", ".join(missing)),
            )
        else:
            add(findings, "PASS", section, "%s reads %s" % (label, ", ".join(fields)))

    # Email prefers the access-form address, then the primary contact.
    access = component_body(text, "AccessPathwaySection")
    email_order = access.find("dap_url_email")
    primary_order = access.find("dap_primary_email")
    if email_order != -1 and primary_order != -1 and email_order < primary_order:
        add(findings, "PASS", section, "Access email prefers dap_url_email over dap_primary_email")
    else:
        add(
            findings,
            "FAIL",
            section,
            "Access email must prefer dap_url_email, then dap_primary_email",
        )


def check_dataset_list(findings, text):
    section = "Dataset list"
    grid = component_body(text, "DatasetList")
    for field, label in DATASET_LIST_SOURCES:
        token = 'source="%s"' % field
        if token in grid:
            add(findings, "PASS", section, "%s column reads %s" % (label, field))
        else:
            add(findings, "FAIL", section, "%s column is not bound to %s" % (label, field))

    project = component_body(text, "ProjectAcronymWithTooltip")
    if "p_acronym" in project and "p_title" in project:
        add(findings, "PASS", section, "Project column shows p_acronym and tooltip p_title")
    else:
        add(findings, "FAIL", section, "Project column must show p_acronym with p_title as the tooltip")

    access = component_body(text, "getExternalAccessUrl") + component_body(text, "DacEmailButton")
    positions = [access.find(field) for field in ACCESS_PATHWAY_FIELDS]
    if all(pos != -1 for pos in positions) and positions == sorted(positions):
        add(
            findings,
            "PASS",
            section,
            "Get button uses %s in that order" % ", ".join(ACCESS_PATHWAY_FIELDS),
        )
    else:
        add(
            findings,
            "FAIL",
            section,
            "Get button must use %s in that order" % ", ".join(ACCESS_PATHWAY_FIELDS),
        )

    exporter = component_body(text, "exporter")
    if "d_subjects" in exporter and "sample_size" not in exporter:
        add(findings, "PASS", section, "CSV export sample size reads d_subjects")
    else:
        add(
            findings,
            "FAIL",
            section,
            "CSV export sample size must read d_subjects (header sample_size does not)",
        )


def check_access_priority(findings, text):
    section = "Data provider"
    match = re.search(r"const computeAccessPriority[\s\S]*?return 4;", text)
    body = match.group(0) if match else ""
    positions = [body.find(field) for field in ACCESS_PATHWAY_FIELDS]
    if all(pos != -1 for pos in positions) and positions == sorted(positions):
        add(
            findings,
            "PASS",
            section,
            "Dataset sort priority uses %s in that order" % ", ".join(ACCESS_PATHWAY_FIELDS),
        )
    else:
        add(
            findings,
            "FAIL",
            section,
            "Dataset sort priority must use %s in that order" % ", ".join(ACCESS_PATHWAY_FIELDS),
        )

    if "d_catalogue_ready === 'Yes'" in text or 'd_catalogue_ready === "Yes"' in text:
        add(findings, "PASS", section, "Dataset list keeps records where d_catalogue_ready is Yes")
    else:
        add(findings, "FAIL", section, "Dataset list must filter on d_catalogue_ready === 'Yes'")

    if "datasetCounts[record.record_id]" in text:
        add(findings, "PASS", section, "Project dataset count is the catalogue-ready count for record_id")
    else:
        add(findings, "FAIL", section, "Project dataset count must be counted by record_id")

    if "assignProjectIds" in text and "id: projectIds[i]" in text and "id: record.record_id" not in text:
        add(findings, "PASS", section, "Project URL id is the project name, not the record number")
    else:
        add(findings, "FAIL", section, "Project URL id must come from assignProjectIds, not record_id")

    if "list_name: (acronym || title).toLowerCase()" in text and "record.p_acronym" in text:
        add(findings, "PASS", section, "Project list order uses p_acronym, then p_title")
    else:
        add(findings, "FAIL", section, "Project list order must use p_acronym, then p_title")

    search = text
    if (
        "record.p_acronym" in search
        and "record.p_title" in search
        and "project_name" in search
    ):
        add(findings, "PASS", section, "Project name search reads p_acronym and p_title")
    else:
        add(findings, "FAIL", section, "Project name search must read p_acronym and p_title")

    missing = [field for field in COMMA_SEPARATED_FIELDS if "'%s'" % field not in text]
    if missing:
        add(
            findings,
            "FAIL",
            section,
            "Comma-separated filters missing %s" % ", ".join(missing),
        )
    else:
        add(
            findings,
            "PASS",
            section,
            "Comma-separated filters include %d multi-value fields" % len(COMMA_SEPARATED_FIELDS),
        )


def check_projects(findings, text):
    section = "Project pages"
    card = component_body(text, "ProjectCardWrapper")
    required = ["p_acronym", "p_title", "p_description", "p_website", "p_keywords"]
    missing = [field for field in required if ("record.%s" % field) not in card and field not in card]
    if not missing and "record.p_acronym" in card and "record.p_title" in card:
        add(findings, "PASS", section, "Project card reads %s" % ", ".join(required))
    else:
        add(findings, "FAIL", section, "Project card is missing %s" % ", ".join(missing or required))

    if 'sort={{ field: \'list_name\', order: \'ASC\' }}' in text or 'field: "list_name"' in text:
        add(findings, "PASS", section, "Project list sorts by list_name")
    else:
        add(findings, "FAIL", section, "Project list must sort by list_name")


def check_project_show(findings, text):
    section = "Project page"
    header = component_body(text, "ProjectHeader")
    if "p_acronym" in header and "p_title" in header:
        add(findings, "PASS", section, "Heading reads p_acronym and p_title")
    else:
        add(findings, "FAIL", section, "Heading must read p_acronym and p_title")

    overview = component_body(text, "OverviewSection")
    if "p_description" in overview:
        add(findings, "PASS", section, "Overview reads p_description")
    else:
        add(findings, "FAIL", section, "Overview must read p_description")

    table = component_body(text, "DatasetsTable")
    table_fields = ["p_acronym", "d_name", "d_domain", "d_provenance", "d_countries"]
    missing = [field for field in table_fields if field not in table]
    if missing:
        add(findings, "FAIL", section, "Dataset table is missing %s" % ", ".join(missing))
    else:
        add(
            findings,
            "PASS",
            section,
            "Dataset table filters on p_acronym and shows d_name, d_domain, d_provenance, d_countries",
        )

    sidebar = component_body(text, "ProjectSidebar")
    for label, field in (("Funding", "p_funding"), ("Website", "p_website"), ("Tags", "p_keywords")):
        if field in sidebar:
            add(findings, "PASS", section, "%s reads %s" % (label, field))
        else:
            add(findings, "FAIL", section, "%s must read %s" % (label, field))


def check_search(findings, text):
    section = "Home search"
    datasets = component_body(text, "datasetMatchesSearch")
    missing = [field for field in SEARCH_DATASET_FIELDS if "'%s'" % field not in datasets]
    if missing:
        add(findings, "FAIL", section, "Dataset search is missing %s" % ", ".join(missing))
    else:
        add(findings, "PASS", section, "Dataset search reads %s" % ", ".join(SEARCH_DATASET_FIELDS))

    projects = component_body(text, "projectMatchesSearch")
    missing = [field for field in SEARCH_PROJECT_FIELDS if field not in projects]
    if missing:
        add(findings, "FAIL", section, "Project search is missing %s" % ", ".join(missing))
    else:
        add(findings, "PASS", section, "Project search reads %s" % ", ".join(SEARCH_PROJECT_FIELDS))

    if "p_acronym" not in projects:
        add(
            findings,
            "WARN",
            section,
            "Project search does not read p_acronym (the projects page search does)",
        )

    card = component_body(text, "DatasetResultCard") or text
    # The result card is not always a const with that name. Fall back to label windows.
    windows = [
        ("Provenance:", "d_provenance"),
        ("Countries:", "d_countries"),
        ("Permission:", "du_permission"),
        ("N° subjects:", "d_subjects"),
    ]
    for label, field in windows:
        label_at = text.find(label)
        window = text[label_at:label_at + 500] if label_at != -1 else ""
        if ("record.%s" % field) in window:
            add(findings, "PASS", section, "Result %s reads %s" % (label[:-1], field))
        else:
            add(findings, "FAIL", section, "Result %s must read %s" % (label[:-1], field))


def parse_i18n_block(text, resource):
    marker = "%s:" % resource
    start = text.find(marker)
    if start == -1:
        return {}
    fields_at = text.find("fields:", start)
    if fields_at == -1:
        return {}
    next_resource = text.find("\n    },", fields_at)
    block = text[fields_at:next_resource if next_resource != -1 else fields_at + 2000]
    return dict(I18N_PAIR_RE.findall(block))


def check_i18n(findings, text):
    section = "Field labels"
    for resource, expected in (("datasets", I18N_DATASETS), ("projects", I18N_PROJECTS)):
        actual = parse_i18n_block(text, resource)
        for field, label in expected.items():
            if actual.get(field) == label:
                add(findings, "PASS", section, "%s.%s label is %s" % (resource, field, label))
            else:
                add(
                    findings,
                    "FAIL",
                    section,
                    "%s.%s label is %r; expected %r"
                    % (resource, field, actual.get(field), label),
                )
    add(
        findings,
        "WARN",
        section,
        "i18n labels d_provider as Project; the dataset page label for d_provider is Provider, "
        "and the dataset list Project column reads p_acronym",
    )


def check_sidebars(findings, text):
    section = "Dataset filters"
    parsed = {}
    for domain, block in DOMAIN_BLOCK_RE.findall(text):
        parsed[domain] = COLUMN_PAIR_RE.findall(block)

    for domain, expected in DOMAIN_SIDEBAR_FILTERS.items():
        actual = parsed.get(domain)
        if actual is None:
            add(findings, "FAIL", section, "%s sidebar was not found" % domain)
            continue
        if actual == expected:
            add(findings, "PASS", section, "%s sidebar matches %d filters" % (domain, len(expected)))
            continue
        add(findings, "FAIL", section, "%s sidebar does not match the contract" % domain)
        for index, pair in enumerate(expected):
            got = actual[index] if index < len(actual) else None
            if got != pair:
                add(
                    findings,
                    "FAIL",
                    section,
                    "%s row %d is %s; expected %s -> %s"
                    % (domain, index + 1, got, pair[1], pair[0]),
                )
        if len(actual) > len(expected):
            add(
                findings,
                "FAIL",
                section,
                "%s has extra filters %s" % (domain, actual[len(expected):]),
            )

    default_columns = re.findall(r'<FieldValuesFilter column="([^"]+)"\s*/>', text)
    if default_columns == DEFAULT_SIDEBAR_COLUMNS:
        add(
            findings,
            "PASS",
            section,
            "Default sidebar columns are %s" % ", ".join(DEFAULT_SIDEBAR_COLUMNS),
        )
    else:
        add(
            findings,
            "FAIL",
            section,
            "Default sidebar columns are %s; expected %s"
            % (default_columns, DEFAULT_SIDEBAR_COLUMNS),
        )
    add(
        findings,
        "WARN",
        section,
        "Default sidebar Project filter reads redcap_data_access_group; "
        "domain sidebars label p_acronym as Project",
    )


def blank(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def pipeline_acronym(title):
    """Same fill as redcap_data_pipeline.py when p_acronym is empty."""
    text = title if isinstance(title, str) else ""
    parts = text.split(":")
    return parts[0] if parts else ""


def check_json(findings, raw):
    section = "Catalogue JSON"
    datasets = raw.get("datasets")
    projects = raw.get("projects")
    if not isinstance(datasets, list) or not isinstance(projects, list):
        add(findings, "FAIL", section, "JSON must contain projects and datasets arrays")
        return

    ready = [row for row in datasets if row.get("d_catalogue_ready") == "Yes"]
    held = len(datasets) - len(ready)
    add(
        findings,
        "PASS",
        section,
        "%d catalogue-ready datasets, %d held back by d_catalogue_ready, %d projects"
        % (len(ready), held, len(projects)),
    )

    by_id = {}
    duplicate_projects = []
    for project in projects:
        rid = project.get("record_id")
        if not rid:
            add(findings, "FAIL", section, "A project is missing record_id")
            continue
        if rid in by_id:
            duplicate_projects.append(rid)
        by_id[rid] = project
    if duplicate_projects:
        add(findings, "FAIL", section, "Duplicate project record_id values: %s" % duplicate_projects[:5])
    else:
        add(findings, "PASS", section, "Each project has a unique record_id")

    missing_keys = {}
    blank_identity = {field: [] for field in DATASET_IDENTITY_FIELDS}
    orphans = []
    mismatches = {field: [] for field in PROJECT_FIELDS_ON_DATASETS}

    for row in ready:
        rid = row.get("record_id")
        name = row.get("d_name") or rid or "(unnamed)"
        for field in DATASET_VARIABLES:
            if field not in row:
                missing_keys.setdefault(field, []).append(name)
        for field in DATASET_IDENTITY_FIELDS:
            if blank(row.get(field)):
                blank_identity[field].append(str(name))
        parent = by_id.get(rid)
        if parent is None:
            orphans.append(str(name))
            continue
        for field in PROJECT_FIELDS_ON_DATASETS:
            left = "" if row.get(field) is None else str(row.get(field))
            right = "" if parent.get(field) is None else str(parent.get(field))
            if left == right:
                continue
            if (
                field == "p_acronym"
                and blank(parent.get("p_acronym"))
                and left == pipeline_acronym(parent.get("p_title"))
            ):
                continue
            mismatches[field].append("%s (%s)" % (name, rid))

    if missing_keys:
        for field, names in sorted(missing_keys.items()):
            add(
                findings,
                "FAIL",
                section,
                "%s is missing on %d catalogue-ready dataset(s), first: %s"
                % (field, len(names), names[0]),
            )
    else:
        add(
            findings,
            "PASS",
            section,
            "Catalogue-ready datasets include all %d displayed variables" % len(DATASET_VARIABLES),
        )

    for field, names in blank_identity.items():
        if names:
            add(
                findings,
                "WARN",
                section,
                "%s is blank on %d catalogue-ready dataset(s): %s"
                % (field, len(names), "; ".join(names[:5])),
            )

    if orphans:
        add(
            findings,
            "FAIL",
            section,
            "%d catalogue-ready dataset(s) have no project for record_id: %s"
            % (len(orphans), "; ".join(orphans[:5])),
        )
    else:
        add(findings, "PASS", section, "Every catalogue-ready dataset joins a project on record_id")

    any_mismatch = False
    for field, names in mismatches.items():
        if not names:
            continue
        any_mismatch = True
        add(
            findings,
            "FAIL",
            section,
            "Dataset %s differs from the project record on %d row(s): %s"
            % (field, len(names), "; ".join(names[:5])),
        )
    if not any_mismatch:
        add(
            findings,
            "PASS",
            section,
            "Project fields on datasets match the project record "
            "(blank p_acronym may be filled from p_title)",
        )

    project_missing = {}
    for project in projects:
        for field in PROJECT_VARIABLES:
            if field not in project:
                project_missing.setdefault(field, 0)
                project_missing[field] += 1
    if project_missing:
        for field, count in sorted(project_missing.items()):
            add(findings, "FAIL", section, "%s is missing on %d project(s)" % (field, count))
    else:
        add(findings, "PASS", section, "Projects include %s" % ", ".join(PROJECT_VARIABLES))

    sidebar_fields = set(DEFAULT_SIDEBAR_COLUMNS)
    for rows in DOMAIN_SIDEBAR_FILTERS.values():
        sidebar_fields.update(column for column, _label in rows)
    if ready:
        keys = set()
        for row in ready:
            keys.update(row.keys())
        absent = sorted(field for field in sidebar_fields if field not in keys)
        if absent:
            add(findings, "FAIL", section, "Filter columns missing from datasets: %s" % ", ".join(absent))
        else:
            add(findings, "PASS", section, "All %d filter columns exist on dataset records" % len(sidebar_fields))


def print_sample(raw):
    datasets = raw.get("datasets") or []
    ready = [row for row in datasets if row.get("d_catalogue_ready") == "Yes" and row.get("d_name")]
    if not ready:
        return
    row = ready[0]
    print()
    print("Sample catalogue-ready dataset")
    print("-" * 60)
    print("record_id: %s" % row.get("record_id"))
    slots = [("Description", "d_description")] + list(DATASET_DETAIL_FIELDS)
    slots += [
        ("Tags", "p_keywords"),
        ("Data Use Conditions", "du_permission"),
        ("Data user modifier (filter only)", "du_modifier"),
        ("Publication", "dap_pub_doi"),
        ("Other publications", "dap_publications_other"),
        ("Workspace", "d_workspace"),
        ("Repository", "dap_repo_url"),
        ("Access email", "dap_url_email"),
        ("Primary email", "dap_primary_email"),
        ("Other contact", "dap_other_contact_link"),
    ]
    for label, field in slots:
        value = row.get(field, "")
        text = "" if value is None else str(value).replace("\n", " ")
        if len(text) > 90:
            text = text[:87] + "..."
        print("  %-28s %-24s %s" % (label, field, text or "(blank)"))


def print_report(findings):
    print("=" * 60)
    print("WEBSITE QC")
    print("=" * 60)
    current = None
    for finding in findings:
        if finding.section != current:
            current = finding.section
            print()
            print(current)
            print("-" * 60)
        print("  %s  %s" % (finding.status.ljust(4), finding.message))

    passed = sum(1 for item in findings if item.status == "PASS")
    failed = sum(1 for item in findings if item.status == "FAIL")
    warned = sum(1 for item in findings if item.status == "WARN")
    print()
    print("=" * 60)
    print("Passed %d, failed %d, warnings %d" % (passed, failed, warned))
    print("=" * 60)
    return failed, warned


def main():
    parser = argparse.ArgumentParser(description="Check that the catalogue UI reads the correct REDCap variables.")
    parser.add_argument("--json-path", default=str(DEFAULT_JSON), help="Path to redcap_data.json")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    args = parser.parse_args()

    findings = []
    files = {
        "DatasetShow.tsx": SRC / "DatasetShow.tsx",
        "datasets.tsx": SRC / "datasets.tsx",
        "createDataProvider.ts": SRC / "createDataProvider.ts",
        "projects.tsx": SRC / "projects.tsx",
        "ProjectShow.tsx": SRC / "ProjectShow.tsx",
        "SearchResults.tsx": SRC / "SearchResults.tsx",
        "i18nProvider.ts": SRC / "i18nProvider.ts",
    }
    missing_files = [name for name, path in files.items() if not path.is_file()]
    if missing_files:
        print("Missing source files: %s" % ", ".join(missing_files), file=sys.stderr)
        return 1

    sources = {name: read_text(path) for name, path in files.items()}
    check_dataset_detail(findings, sources["DatasetShow.tsx"])
    check_dataset_list(findings, sources["datasets.tsx"])
    check_sidebars(findings, sources["datasets.tsx"])
    check_access_priority(findings, sources["createDataProvider.ts"])
    check_projects(findings, sources["projects.tsx"])
    check_project_show(findings, sources["ProjectShow.tsx"])
    check_search(findings, sources["SearchResults.tsx"])
    check_i18n(findings, sources["i18nProvider.ts"])

    json_path = Path(args.json_path)
    if not json_path.is_file():
        add(findings, "FAIL", "Catalogue JSON", "File not found: %s" % json_path)
        raw = {}
    else:
        try:
            raw = json.loads(json_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            add(findings, "FAIL", "Catalogue JSON", "Invalid JSON: %s" % exc)
            raw = {}
        else:
            check_json(findings, raw)

    failed, warned = print_report(findings)
    if raw:
        print_sample(raw)

    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
