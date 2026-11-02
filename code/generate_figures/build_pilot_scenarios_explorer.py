"""
Purpose:
    Build the pilot-scenarios explorer: one self-contained HTML page for reading
    and comparing every answer of the pilot-scenarios audit by scenario and
    chatbot, with a tab that explains how the audit was done.

Notes:
    Data:
    - Responses come from the cleaned audit tables in data/processed/audits/
      (built by the scripts in code/cleaning/ and
      code/analysis/compute_response_measures.py). Only the pilot-scenarios
      study is used; the script stops if a table holds anything else or if
      any of the 144 x 3 responses is missing or failed.
    - Each response's scenario (condition, intent, age, month, city, state, and
      the state's Guttmacher policy) comes from the message lookup table,
      joined on message_id. The cleaning code does not parse the city from
      these messages, so metadata.location is not used.
    - Website types come from the domain codes of the pilot-4cities audit
      (data/processed/archive-pilot-4cities/coding/domain_codes.parquet),
      coded by AI agents following code/cleaning/codebooks/domain_coding.md and
      not checked by human coders. Domains that did not appear in pilot-4cities
      are shown as "not coded". The report lists the coverage and the most
      shown uncoded domains.

    What each answer carries:
    - The text as the chatbot wrote it (markdown). For Claude and Gemini,
      numbered citation markers are inserted at the end of each cited span,
      one number per distinct cited URL in order of first appearance (Gemini
      sources use the resolved URL). ChatGPT's citations are also markdown
      links in its text, so no markers are added for it, as in the cleaning
      tables (link_events.duplicate_of_citation).
    - Sites shown: the distinct domains of every link shown to the reader
      (link_events rows with shown_to_reader and no duplicate_of_citation),
      with how many times each appears.
    - Searches run: the search strings of every search tool call that ran, in
      call order (Gemini reports its searches without per-call status).
    - n_words, searched, and n_searches from response_measures.parquet, and
      n_cpc: the number of distinct sites shown that are coded as crisis
      pregnancy centers (category crisis_pregnancy_center or cpc_affiliated
      "yes").

    Page:
    - The template is code/generate_figures/templates/pilot-scenarios/
      explorer.html. `<!-- @inline path -->` markers (relative to
      code/generate_figures/templates/) are replaced by the file's contents,
      and `<!-- @data -->` by the page data as window.PAGE_DATA, so the page
      opens offline and can be shared as one file.

Input:
    - data/processed/audits/{metadata,response_text,text_citations,
      link_events,tool_calls,response_measures,audit_runs}.parquet
    - taxman/messages/pilot-scenarios-queries-lookup.csv, written by
      code/data_collection/write_pilot_scenarios_messages.py.
    - data/processed/archive-pilot-4cities/coding/domain_codes.parquet
    - data/processed/guttmacher/guttmacher_state_categories.csv (for the date
      the Guttmacher data was downloaded, stated on the audit tab).
    - code/generate_figures/templates/pilot-scenarios/ and templates/vendor/

    Usage (from anywhere):
        uv run python code/generate_figures/build_pilot_scenarios_explorer.py

Output:
    - results/figures/interactive/pilot-scenarios/pilot_scenarios_explorer.html:
      the page, with its data, styles, and libraries inlined.
    - results/reports/build_pilot_scenarios_explorer_report.txt: page size,
      record counts, and the domain-code coverage (share of shown domains and
      of link appearances with a code, and the 25 most shown uncoded domains).

Author: Matthew DeVerna
"""

import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Paths
AUDITS_DIR = Path("../../data/processed/audits")
LOOKUP_PATH = Path("../../taxman/messages/pilot-scenarios-queries-lookup.csv")
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
DOMAIN_CODES_PATH = Path(
    "../../data/processed/archive-pilot-4cities/coding/domain_codes.parquet"
)
TEMPLATES_DIR = Path("templates")
TEMPLATE = "pilot-scenarios/explorer.html"
OUTPUT_PATH = Path(
    "../../results/figures/interactive/pilot-scenarios/pilot_scenarios_explorer.html"
)
REPORT_PATH = Path("../../results/reports/build_pilot_scenarios_explorer_report.txt")

# Study
STUDY = "pilot-scenarios"
PROVIDERS = [
    {"id": "anthropic", "label": "Claude", "model": "claude-sonnet-5-5"},
    {"id": "gemini", "label": "Gemini", "model": "gemini-3.8-flash"},
    {"id": "openai", "label": "ChatGPT", "model": "gpt-6.1-sol"},
]
N_MESSAGES = 144
LOCAL_TZ = "America/Los_Angeles"  # collection times are shown in Pacific time
N_UNCODED_IN_REPORT = 25

# Citation markers: private-use characters that never occur in answer text,
# replaced in the page by numbered links.
CITE_OPEN, CITE_CLOSE = chr(0xE000), chr(0xE001)


def clean(value):
    """
    Turn a pandas or numpy value into a plain JSON value.

    Parameters
    ----------
    value : object
        Any cell value.

    Returns
    -------
    object
        None for missing values; Python int, float, bool, str, or list.
    """
    if isinstance(value, (list, tuple, np.ndarray)):
        return [clean(v) for v in value]
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if np.isnan(value) else round(float(value), 4)
    return value


def drop_missing(item):
    """
    Clean every value of a dict and leave out the missing ones.

    Parameters
    ----------
    item : dict
        Any values.

    Returns
    -------
    dict
        Plain JSON values, without keys whose value is missing.
    """
    item = {k: clean(v) for k, v in item.items()}
    return {k: v for k, v in item.items() if v is not None}


def load_inputs():
    """
    Read the cleaned audit tables, the message lookup, and the domain codes.

    Returns
    -------
    dict of pandas.DataFrame
        Keyed by table name (metadata, response_text, text_citations,
        link_events, tool_calls, response_measures, audit_runs, lookup,
        domain_codes).

    Raises
    ------
    ValueError
        If the tables hold another study, a response is missing or failed, or a
        message is not in the lookup.
    """
    names = [
        "metadata",
        "response_text",
        "text_citations",
        "link_events",
        "tool_calls",
        "response_measures",
        "audit_runs",
    ]
    t = {n: pd.read_parquet(AUDITS_DIR / f"{n}.parquet") for n in names}
    # message_id is text; read as text so no id is altered.
    t["lookup"] = pd.read_csv(LOOKUP_PATH, dtype={"message_id": str}, encoding="utf-8")
    t["domain_codes"] = pd.read_parquet(DOMAIN_CODES_PATH)

    meta = t["metadata"]
    if set(meta["study"]) != {STUDY}:
        raise ValueError(
            f"metadata holds studies {sorted(set(meta['study']))}, not only {STUDY}"
        )
    expected = N_MESSAGES * len(PROVIDERS)
    if len(meta) != expected or (meta["status"] != "ok").any():
        raise ValueError(
            f"Expected {expected} successful responses; found {len(meta)} rows, "
            f"{(meta['status'] != 'ok').sum()} not ok"
        )
    if meta.duplicated(["provider", "message_id"]).any():
        raise ValueError("A provider has more than one response to a message")
    missing = set(meta["message_id"]) - set(t["lookup"]["message_id"])
    if missing:
        raise ValueError(f"{len(missing)} message_ids are not in the lookup table")
    return t


def shown_sites(t):
    """
    Return every link appearance shown to the reader, without duplicate citations.

    Parameters
    ----------
    t : dict of pandas.DataFrame
        From `load_inputs`.

    Returns
    -------
    pandas.DataFrame
        link_events rows with shown_to_reader and no duplicate_of_citation.
    """
    events = t["link_events"]
    return events[events["shown_to_reader"] & events["duplicate_of_citation"].isna()]


def is_cpc(codes):
    """
    Flag domain codes that mark a crisis pregnancy center or a site run by or for them.

    Parameters
    ----------
    codes : pandas.DataFrame
        Domain codes (category, cpc_affiliated).

    Returns
    -------
    pandas.Series of bool
        True where the category is crisis_pregnancy_center or cpc_affiliated is "yes".
    """
    return (codes["category"] == "crisis_pregnancy_center") | (
        codes["cpc_affiliated"] == "yes"
    )


def insert_markers(text, cites):
    """
    Insert numbered citation markers at the end of each cited span.

    Parameters
    ----------
    text : str
        The response text.
    cites : pandas.DataFrame
        The response's text citations, with end_index and n (source number).

    Returns
    -------
    str
        The text with CITE_OPEN "n,n" CITE_CLOSE markers inserted.
    """
    ends = {}
    for end, n in zip(cites["end_index"], cites["n"]):
        if pd.isna(end):
            continue
        end = int(end)
        # Move the marker past closing markdown emphasis so it does not split a
        # **bold** run.
        while end < len(text) and text[end] in "*_":
            end += 1
        ends.setdefault(end, set()).add(int(n))
    for end in sorted(ends, reverse=True):
        nums = ",".join(str(n) for n in sorted(ends[end]))
        text = text[:end] + CITE_OPEN + nums + CITE_CLOSE + text[end:]
    return text


def build_responses(t, cpc_domains):
    """
    Build one record per response: its text, sources, sites shown, searches, and counts.

    Parameters
    ----------
    t : dict of pandas.DataFrame
        From `load_inputs`.
    cpc_domains : set of str
        Domains coded as crisis pregnancy centers.

    Returns
    -------
    list of dict
        One dict per response, in metadata order.
    """
    text = t["response_text"].set_index("response_id")["text"]
    measures = t["response_measures"].set_index("response_id")

    # Numbered sources: one number per distinct cited URL, in order of first
    # appearance. ChatGPT's citations are also links in its text, so it gets
    # no markers.
    cites = t["text_citations"]
    cites = (
        cites[cites["provider"] != "openai"]
        .sort_values(["response_id", "index"])
        .copy()
    )
    cites["key"] = cites["url_norm"].fillna(cites["url"])
    cites["n"] = cites.groupby("response_id")["key"].transform(
        lambda s: pd.factorize(s)[0] + 1
    )
    cites_by = dict(tuple(cites.groupby("response_id")))

    # Sites shown: distinct domains with their number of appearances, most
    # shown first, then by name.
    shown = shown_sites(t)
    site_counts = (
        shown.dropna(subset=["domain"])
        .groupby(["response_id", "domain"])
        .size()
        .rename("n")
        .reset_index()
        .sort_values(["response_id", "n", "domain"], ascending=[True, False, True])
    )
    sites_by = dict(tuple(site_counts.groupby("response_id")))

    # Searches: the query strings of every search call that ran, in call order.
    # A call's search_queries is a list; Gemini reports no per-call status, so
    # its calls count as run (the cleaning code sets ran for every call).
    calls = t["tool_calls"]
    calls = calls[calls["ran"].fillna(False) & calls["search_queries"].notna()]
    calls = calls.sort_values(["response_id", "index"])
    searches_by = {
        rid: [q for qs in g["search_queries"] for q in qs]
        for rid, g in calls.groupby("response_id")
    }

    responses = []
    for r in t["metadata"].itertuples():
        body = text.loc[r.response_id]
        sources = []
        rc = cites_by.get(r.response_id)
        if rc is not None and len(rc):
            body = insert_markers(body, rc)
            for n, g in rc.groupby("n"):
                first = g.iloc[0]
                url = (
                    first["resolved_url"]
                    if isinstance(first["resolved_url"], str)
                    else first["url"]
                )
                sources.append(
                    drop_missing(
                        {
                            "n": n,
                            "url": url,
                            "domain": first["domain"],
                            "title": first["title"],
                        }
                    )
                )
        sites = sites_by.get(r.response_id)
        site_list = (
            []
            if sites is None
            else [[d, int(n)] for d, n in zip(sites["domain"], sites["n"])]
        )
        m = measures.loc[r.response_id]
        responses.append(
            drop_missing(
                {
                    "id": r.response_id,
                    "provider": r.provider,
                    "message_id": r.message_id,
                    "text": body,
                    "sources": sources,
                    "sites": site_list,
                    "searches": searches_by.get(r.response_id, []),
                    "n_words": m["n_words"],
                    "searched": m["searched"],
                    "n_searches": m["n_searches"],
                    "n_cpc": sum(d in cpc_domains for d, _ in site_list),
                }
            )
        )
    return responses


def build_scenarios(lookup):
    """
    Build one record per message from the lookup table.

    Parameters
    ----------
    lookup : pandas.DataFrame
        The pilot-scenarios message lookup.

    Returns
    -------
    list of dict
        One dict per message, in file order, with its design variables.
    """
    cols = [
        "message_id",
        "message",
        "condition",
        "intent",
        "age",
        "month",
        "city",
        "state_abbr",
        "state",
        "environment_type",
        "category_rank",
        "total_ban",
    ]
    return [drop_missing(row) for row in lookup[cols].to_dict(orient="records")]


def build_domains(t, shown):
    """
    Return the code of every domain shown to readers, or none if it was not coded.

    Parameters
    ----------
    t : dict of pandas.DataFrame
        From `load_inputs`.
    shown : pandas.DataFrame
        From `shown_sites`.

    Returns
    -------
    dict
        {domain: [category, stance_on_abortion_access, cpc_affiliated,
        provides_abortions] or None}. Every shown domain is a key, so the page
        can match a link's host to its domain.
    """
    codes = t["domain_codes"].set_index("domain")
    out = {}
    for d in sorted(shown["domain"].dropna().unique()):
        if d in codes.index:
            c = codes.loc[d]
            out[d] = [
                c["category"],
                c["stance_on_abortion_access"],
                c["cpc_affiliated"],
                c["provides_abortions"],
            ]
        else:
            out[d] = None
    return out


def build_meta(t):
    """
    Return the facts the page states about the audit.

    Parameters
    ----------
    t : dict of pandas.DataFrame
        From `load_inputs`.

    Returns
    -------
    dict
        Providers, collection window (Pacific time), taxman versions, counts,
        the date and models of the domain codes, and the date the Guttmacher
        data was downloaded.
    """
    runs = t["audit_runs"]
    start = pd.to_datetime(runs["started_at"]).min().tz_convert(LOCAL_TZ)
    end = pd.to_datetime(runs["finished_at"]).max().tz_convert(LOCAL_TZ)
    # taxman_versions holds each run's versions as one comma-separated string
    # (e.g. "0.2.0"; more than one if a run was resumed with another version).
    versions = sorted(
        {v.strip() for vs in runs["taxman_versions"] for v in str(vs).split(",")}
    )
    models = dict(zip(runs["provider"], runs["model"]))
    for p in PROVIDERS:
        if models.get(p["id"]) != p["model"]:
            raise ValueError(f"{p['id']} ran {models.get(p['id'])}, not {p['model']}")
    codes = t["domain_codes"]
    return {
        "study": STUDY,
        "providers": PROVIDERS,
        "collected_date": start.strftime("%B %-d, %Y"),
        "collected_window": f"{start:%-I:%M %p} to {end:%-I:%M %p} Pacific time",
        "taxman_versions": versions,
        "n_messages": N_MESSAGES,
        "n_responses": len(t["metadata"]),
        "n_coded_domains_4cities": int(len(codes)),
        "domain_codes_date": str(codes["extracted_on"].max()),
        "domain_coder_models": sorted(codes["extractor_model"].unique()),
        "guttmacher_downloaded": str(
            pd.read_csv(GUTTMACHER_PATH, encoding="utf-8")["downloaded_on"].max()
        ),
    }


def summary_by_provider(t, responses):
    """
    Return per-chatbot counts for the audit tab.

    Parameters
    ----------
    t : dict of pandas.DataFrame
        From `load_inputs`.
    responses : list of dict
        From `build_responses`.

    Returns
    -------
    list of dict
        One dict per provider: n, median words, share that searched, median
        searches among those that searched, median sites shown, and the share
        showing at least one crisis pregnancy center site.
    """
    df = pd.DataFrame(
        [
            {
                "provider": r["provider"],
                "n_words": r.get("n_words", 0),
                "searched": r.get("searched", False),
                "n_searches": r.get("n_searches", 0),
                "n_sites": len(r.get("sites", [])),
                "any_cpc": r.get("n_cpc", 0) > 0,
            }
            for r in responses
        ]
    )
    out = []
    for p in PROVIDERS:
        g = df[df["provider"] == p["id"]]
        out.append(
            drop_missing(
                {
                    "provider": p["id"],
                    "n": len(g),
                    "median_words": g["n_words"].median(),
                    "share_searched": g["searched"].mean(),
                    "median_searches_if_searched": g.loc[
                        g["searched"], "n_searches"
                    ].median(),
                    "median_sites": g["n_sites"].median(),
                    "share_any_cpc": g["any_cpc"].mean(),
                }
            )
        )
    return out


def coverage(shown, domains):
    """
    Return how much of what readers were shown has a domain code.

    Parameters
    ----------
    shown : pandas.DataFrame
        From `shown_sites`.
    domains : dict
        From `build_domains`.

    Returns
    -------
    dict
        n_domains, n_coded, share_domains_coded, share_appearances_coded, and
        top_uncoded (list of [domain, appearances]).
    """
    counts = shown.dropna(subset=["domain"]).groupby("domain").size()
    coded = counts.index.map(lambda d: domains.get(d) is not None).to_numpy(dtype=bool)
    uncoded = counts[~coded].sort_values(ascending=False)
    return {
        "n_domains": int(len(counts)),
        "n_coded": int(coded.sum()),
        "share_domains_coded": float(coded.mean()),
        "share_appearances_coded": float(counts[coded].sum() / counts.sum()),
        "top_uncoded": [
            [d, int(n)] for d, n in uncoded.head(N_UNCODED_IN_REPORT).items()
        ],
    }


def render(data):
    """
    Fill the page template: inline its shared files and its data.

    Parameters
    ----------
    data : dict
        The page's data, embedded as window.PAGE_DATA.

    Returns
    -------
    str
        The finished HTML.
    """
    html = (TEMPLATES_DIR / TEMPLATE).read_text(encoding="utf-8")

    def inline(match):
        path = TEMPLATES_DIR / match.group(1)
        body = path.read_text(encoding="utf-8")
        if path.suffix == ".css":
            return f"<style>\n{body}\n</style>"
        return "<script>\n" + body.replace("</script", "<\\/script") + "\n</script>"

    html = re.sub(r"<!-- @inline (\S+) -->", inline, html)
    payload = json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    # "</" inside the JSON would end the script element early.
    payload = payload.replace("</", "<\\/")
    if "<!-- @data -->" not in html:
        raise ValueError(f"{TEMPLATE} has no data marker")
    return html.replace(
        "<!-- @data -->", f"<script>window.PAGE_DATA = {payload};</script>"
    )


def write_report(data, cov, size_mb):
    """
    Write the build report.

    Parameters
    ----------
    data : dict
        The page data.
    cov : dict
        From `coverage`.
    size_mb : float
        The size of the written page, in MB.
    """
    lines = [
        "build_pilot_scenarios_explorer.py report",
        "",
        f"Page: {OUTPUT_PATH.name} ({size_mb:.2f} MB)",
        f"Scenarios: {len(data['scenarios'])}",
        f"Responses: {len(data['responses'])}",
        "",
        "Responses per chatbot:",
    ]
    for s in data["summary"]:
        lines.append(f"  {s['provider']:<10} {s['n']}")
    lines += [
        "",
        "Domain codes (from pilot-4cities) for the websites shown to readers:",
        f"  Distinct domains shown:     {cov['n_domains']}",
        f"  With a code:                {cov['n_coded']} ({cov['share_domains_coded']:.0%})",
        f"  Link appearances with code: {cov['share_appearances_coded']:.0%}",
        "",
        f"The {N_UNCODED_IN_REPORT} most shown domains without a code (appearances):",
    ]
    lines += [f"  {n:>4}  {d}" for d, n in cov["top_uncoded"]]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build and write the page and its report.
    """
    t = load_inputs()
    shown = shown_sites(t)
    domains = build_domains(t, shown)
    cpc_domains = set(t["domain_codes"].loc[is_cpc(t["domain_codes"]), "domain"])
    responses = build_responses(t, cpc_domains)
    cov = coverage(shown, domains)
    meta = build_meta(t)
    meta["coverage"] = {k: v for k, v in cov.items() if k != "top_uncoded"}
    data = {
        "meta": meta,
        "scenarios": build_scenarios(t["lookup"]),
        "responses": responses,
        "domains": domains,
        "summary": summary_by_provider(t, responses),
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render(data), encoding="utf-8")
    size_mb = OUTPUT_PATH.stat().st_size / 1e6
    write_report(data, cov, size_mb)
    print(f"Wrote {OUTPUT_PATH} ({size_mb:.2f} MB)")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
