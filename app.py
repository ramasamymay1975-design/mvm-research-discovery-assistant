import os, re, io, time, xml.etree.ElementTree as ET
from datetime import date
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
st.set_page_config(page_title="MVM Research Discovery Assistant", page_icon="📚", layout="wide")

APP_NAME = "MVM Research Discovery Assistant"
HEADERS = {"User-Agent": "MVMResearchDiscoveryAssistant/1.0 (academic library research discovery)"}
TIMEOUT = 25

def clean_html(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", value).strip()

def get_json(url, params=None, headers=None):
    r = requests.get(url, params=params, headers=headers or HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()

def normalize(title, authors="", year="", source="", doi="", abstract="", url="", oa=False):
    title = clean_html(title)
    if not title:
        return None
    return {
        "title": title,
        "authors": clean_html(authors),
        "year": str(year or ""),
        "source": source,
        "doi": doi or "",
        "abstract": clean_html(abstract),
        "url": url or "",
        "open_access": bool(oa),
    }

def search_openalex(q, limit, year_from, year_to):
    params = {"search": q, "per-page": min(limit, 100),
              "select": "id,doi,title,publication_year,authorships,primary_location,open_access,biblio"}
    filters = []
    if year_from: filters.append(f"from_publication_date:{year_from}-01-01")
    if year_to: filters.append(f"to_publication_date:{year_to}-12-31")
    if filters: params["filter"] = ",".join(filters)
    key = os.getenv("OPENALEX_API_KEY", "").strip()
    if key: params["api_key"] = key
    data = get_json("https://api.openalex.org/works", params)
    out = []
    for x in data.get("results", []):
        authors = ", ".join(a.get("author", {}).get("display_name", "") for a in x.get("authorships", [])[:8])
        loc = (x.get("primary_location") or {}).get("landing_page_url") or ""
        doi = x.get("doi") or ""
        oa = (x.get("open_access") or {}).get("is_oa", False)
        out.append(normalize(x.get("title"), authors, x.get("publication_year"), "OpenAlex", doi,
                             "", doi or loc or x.get("id"), oa))
    return out

def search_crossref(q, limit, year_from, year_to):
    params = {"query": q, "rows": min(limit, 100), "select": "title,author,published,container-title,DOI,URL,type"}
    filters = []
    if year_from: filters.append(f"from-pub-date:{year_from}")
    if year_to: filters.append(f"until-pub-date:{year_to}")
    if filters: params["filter"] = ",".join(filters)
    data = get_json("https://api.crossref.org/works", params)
    out = []
    for x in data.get("message", {}).get("items", []):
        authors = ", ".join(" ".join(filter(None, [a.get("given"), a.get("family")])) for a in x.get("author", [])[:8])
        pub = x.get("published", {}).get("date-parts", [[""]])[0]
        year = pub[0] if pub else ""
        journal = (x.get("container-title") or [""])[0]
        doi = x.get("DOI", "")
        out.append(normalize((x.get("title") or [""])[0], authors, year, "Crossref" + (f" · {journal}" if journal else ""),
                             doi, "", x.get("URL") or (f"https://doi.org/{doi}" if doi else ""), False))
    return out

def search_pubmed(q, limit, year_from, year_to):
    term = q
    if year_from or year_to:
        lo, hi = year_from or "1900", year_to or str(date.today().year)
        term += f' AND ("{lo}/01/01"[Date - Publication] : "{hi}/12/31"[Date - Publication])'
    data = get_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                    {"db":"pubmed","term":term,"retmode":"json","retmax":min(limit,100)})
    ids = data.get("esearchresult", {}).get("idlist", [])
    if not ids: return []
    xml = requests.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                       params={"db":"pubmed","id":",".join(ids),"retmode":"xml"},
                       headers=HEADERS, timeout=TIMEOUT)
    xml.raise_for_status()
    root = ET.fromstring(xml.text)
    out = []
    for article in root.findall(".//PubmedArticle"):
        title = "".join(article.find(".//ArticleTitle").itertext()) if article.find(".//ArticleTitle") is not None else ""
        abstract = " ".join("".join(a.itertext()) for a in article.findall(".//Abstract/AbstractText"))
        names = []
        for a in article.findall(".//AuthorList/Author"):
            last = a.findtext("LastName", "")
            fore = a.findtext("ForeName", "")
            if last or fore: names.append((fore + " " + last).strip())
        year = article.findtext(".//PubDate/Year", "")
        pmid = article.findtext(".//PMID", "")
        doi = ""
        for aid in article.findall(".//ArticleId"):
            if aid.attrib.get("IdType") == "doi": doi = aid.text or ""
        out.append(normalize(title, ", ".join(names[:8]), year, "PubMed", doi, abstract,
                             f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", False))
    return out

def search_arxiv(q, limit, year_from, year_to):
    # arXiv API query syntax: all:<search words>
    query = " AND ".join(f'all:"{w}"' for w in q.split() if w.strip())
    params = {"search_query": query or "all:" + q, "start": 0, "max_results": min(limit,100),
              "sortBy":"relevance","sortOrder":"descending"}
    url = "https://export.arxiv.org/api/query"
    r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    root = ET.fromstring(r.text)
    ns = {"a":"http://www.w3.org/2005/Atom"}
    out = []
    for entry in root.findall("a:entry", ns):
        title = entry.findtext("a:title", "", ns)
        abstract = entry.findtext("a:summary", "", ns)
        authors = ", ".join(a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)[:8])
        published = entry.findtext("a:published", "", ns)
        year = published[:4] if published else ""
        if year_from and year and int(year) < int(year_from): continue
        if year_to and year and int(year) > int(year_to): continue
        link = entry.findtext("a:id", "", ns)
        out.append(normalize(title, authors, year, "arXiv", "", abstract, link, True))
    return out

def search_doaj(q, limit, year_from, year_to):
    # DOAJ article search API. Search response structure can evolve; parse defensively.
    url = "https://doaj.org/api/search/articles/" + requests.utils.quote(q, safe="")
    data = get_json(url, {"page": 1, "pageSize": min(limit,100)})
    out = []
    for item in data.get("results", []):
        bib = item.get("bibjson", {})
        year = bib.get("year", "")
        if year_from and year and int(year) < int(year_from): continue
        if year_to and year and int(year) > int(year_to): continue
        authors = ", ".join(a.get("name","") for a in bib.get("author", [])[:8])
        links = bib.get("link", [])
        full = next((x.get("url") for x in links if x.get("type") == "fulltext"), "")
        doi = next((x.get("url","").replace("https://doi.org/","") for x in links if "doi.org/" in x.get("url","")), "")
        abstract = bib.get("abstract", "")
        out.append(normalize(bib.get("title"), authors, year, "DOAJ", doi, abstract,
                             full or (f"https://doi.org/{doi}" if doi else ""), bool(full)))
    return out

SEARCHERS = {
    "OpenAlex": search_openalex,
    "DOAJ": search_doaj,
    "PubMed": search_pubmed,
    "arXiv": search_arxiv,
    "Crossref": search_crossref,
}

def deduplicate(records):
    seen, result = set(), []
    for r in records:
        doi = (r.get("doi") or "").lower().replace("https://doi.org/","").strip()
        title = re.sub(r"[^a-z0-9]+", "", r["title"].lower())
        key = "doi:" + doi if doi else "title:" + title
        if key in seen: continue
        seen.add(key)
        result.append(r)
    return result

def ai_literature_review(records, query):
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return "AI summarization is not configured. Add OPENAI_API_KEY to your .env file to enable this feature."
    try:
        from openai import OpenAI
        client = OpenAI(api_key=key)
        source_text = "\n\n".join(
            f"Title: {r['title']}\nAuthors: {r['authors']}\nYear: {r['year']}\nSource: {r['source']}\nAbstract: {r['abstract'][:2500]}"
            for r in records[:25]
        )
        if not source_text.strip():
            return "No abstracts were returned. A reliable literature synthesis cannot be generated from titles alone."
        response = client.responses.create(
            model=os.getenv("OPENAI_MODEL", "gpt-5"),
            input=[
                {"role":"system","content":"You are a careful academic librarian. Synthesize only the supplied records. Do not invent findings, citations, methods, or research gaps. Explicitly state limitations and distinguish evidence from inference. Cite claims using the supplied record titles and years."},
                {"role":"user","content":f"Research question: {query}\n\nPrepare a structured preliminary literature review with: overview, recurring themes, methods/evidence visible in abstracts, disagreements or limitations, possible research gaps (clearly labelled tentative), and a short conclusion. Mention that this is based only on the retrieved sample.\n\nRecords:\n{source_text}"}
            ]
        )
        return response.output_text
    except Exception as e:
        return f"AI request failed: {e}"

st.markdown("""
<style>
.main .block-container {max-width: 1320px; padding-top: 1.5rem;}
.hero {background:linear-gradient(120deg,#143957,#24658a);padding:25px;border-radius:15px;color:white;margin-bottom:18px;}
.hero h1 {color:white;margin:0;} .hero p {color:#e3eef7;margin:6px 0 0;}
.small-muted {color:#687786;font-size:0.88rem;}
</style>
""", unsafe_allow_html=True)

st.markdown(f'<div class="hero"><h1>📚 {APP_NAME}</h1><p>One search interface for scholarly literature discovery, open research and AI-assisted review</p></div>', unsafe_allow_html=True)

with st.sidebar:
    st.header("Search settings")
    selected = st.multiselect("Databases", list(SEARCHERS.keys()), default=list(SEARCHERS.keys()))
    limit = st.slider("Maximum results per database", 5, 50, 15, 5)
    year_from = st.number_input("From publication year", min_value=1900, max_value=2100, value=2020)
    year_to = st.number_input("To publication year", min_value=1900, max_value=2100, value=date.today().year)
    oa_only = st.checkbox("Show only records marked open access", value=False)
    st.divider()
    st.caption("Google Scholar and Lens.org are planned connectors; they require permitted access arrangements.")

st.subheader("What are you researching?")
with st.form("search_form"):
    query = st.text_input("Enter a topic, title, author, DOI or keywords",
                          placeholder="e.g. Artificial intelligence in academic libraries")
    submitted = st.form_submit_button("🔎 Search scholarly databases", type="primary", use_container_width=True)

if "records" not in st.session_state: st.session_state.records = []
if "last_query" not in st.session_state: st.session_state.last_query = ""

if submitted:
    if not query.strip():
        st.warning("Please enter a research topic or search term.")
    elif not selected:
        st.warning("Select at least one database.")
    else:
        all_records, errors = [], []
        progress = st.progress(0, text="Starting database searches...")
        for i, name in enumerate(selected):
            try:
                found = SEARCHERS[name](query.strip(), limit, int(year_from), int(year_to))
                all_records.extend(found)
            except Exception as e:
                errors.append(f"{name}: {e}")
            progress.progress((i+1)/len(selected), text=f"Searched {name}...")
            time.sleep(0.15)
        progress.empty()
        records = deduplicate(all_records)
        if oa_only: records = [r for r in records if r["open_access"]]
        st.session_state.records = records
        st.session_state.last_query = query.strip()
        st.session_state.errors = errors

records = st.session_state.records
if records:
    st.divider()
    st.subheader("Search results")
    c1,c2,c3 = st.columns(3)
    c1.metric("Unique records", len(records))
    c2.metric("Databases represented", len(set(r["source"].split(" · ")[0] for r in records)))
    c3.metric("Marked open access", sum(r["open_access"] for r in records))
    if st.session_state.get("errors"):
        with st.expander("Some database searches returned errors"):
            for err in st.session_state.errors: st.warning(err)
    df = pd.DataFrame(records)
    years = sorted({r["year"] for r in records if r["year"]}, reverse=True)
    f1,f2 = st.columns(2)
    source_filter = f1.multiselect("Filter by database", sorted(df["source"].unique()), default=sorted(df["source"].unique()))
    year_filter = f2.multiselect("Filter by year", years, default=years)
    visible = [r for r in records if r["source"] in source_filter and (not year_filter or r["year"] in year_filter)]
    st.caption(f"Showing {len(visible)} of {len(records)} unique records. Check the original record before citing.")
    for idx, r in enumerate(visible, 1):
        with st.container(border=True):
            st.markdown(f"**{idx}. {r['title']}**")
            st.caption(f"{r['authors'] or 'Author details unavailable'} · {r['year'] or 'Year unavailable'} · {r['source']}")
            if r["abstract"]:
                with st.expander("Abstract"):
                    st.write(r["abstract"])
            meta = []
            if r["doi"]: meta.append(f"DOI: {r['doi']}")
            if r["open_access"]: meta.append("Marked open access")
            if meta: st.caption(" | ".join(meta))
            if r["url"]: st.markdown(f"[Open original record / full-text link]({r['url']})")
    export_df = pd.DataFrame(visible)
    st.download_button("⬇️ Download results as CSV", export_df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="mvm_research_results.csv", mime="text/csv")
    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="Research Results")
    st.download_button("⬇️ Download results as Excel", excel_buffer.getvalue(),
                       file_name="mvm_research_results.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.divider()
    st.subheader("AI-assisted preliminary literature review")
    st.caption("Uses abstracts and metadata returned by the selected databases. It is not a substitute for reading and critically appraising the full papers.")
    if st.button("✨ Generate literature review", type="primary"):
        with st.spinner("Preparing a synthesis of the retrieved records..."):
            st.session_state.review = ai_literature_review(visible, st.session_state.last_query)
    if st.session_state.get("review"):
        st.markdown(st.session_state.review)
        st.download_button("Download literature review",
                           st.session_state.review.encode("utf-8"),
                           file_name="mvm_preliminary_literature_review.md",
                           mime="text/markdown")
elif st.session_state.last_query:
    st.info("No records were returned. Try broader keywords or check the database connection.")

st.divider()
st.caption("MVM College Library · Dindigul | Research discovery prototype. Database coverage and full-text availability depend on each provider.")
