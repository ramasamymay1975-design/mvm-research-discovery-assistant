# MVM Research Discovery Assistant

A Streamlit-based scholarly multidatabase search prototype for MVM College Library.

## Included connectors
- OpenAlex
- DOAJ
- PubMed (NCBI E-utilities)
- arXiv
- Crossref

Google Scholar and Lens.org are intentionally not scraped. Add them only through an authorized API or licensed provider integration. CORE can be added when API credentials and current access terms are confirmed.

## Requirements
- Python 3.10 or newer
- Internet access from the hosting computer/server
- An OpenAlex API key (current OpenAlex API access requires a key)
- Optional OpenAI API key for AI-assisted literature review

## Run on Windows
1. Extract the ZIP file.
2. Install Python 3.10+ from https://www.python.org/downloads/ and enable "Add Python to PATH".
3. Open Command Prompt in this folder.
4. Create a virtual environment:

   `py -m venv .venv`

5. Activate it:

   `.venv\Scripts\activate`

6. Install packages:

   `python -m pip install --upgrade pip`

   `pip install -r requirements.txt`

7. Copy `.env.example` to `.env`.
8. Add your OpenAlex API key. Add an OpenAI API key only if you want AI review.
9. Start the app:

   `streamlit run app.py`

10. Open the local URL shown in the terminal, usually http://localhost:8501.

## College network deployment
For a pilot on a trusted college LAN:

`streamlit run app.py --server.address 0.0.0.0 --server.port 8501`

Then users on the same network can open `http://SERVER-IP:8501`.

Ask the college IT team to:
- reserve a server IP or configure an internal DNS name;
- allow inbound TCP port 8501 only on the internal network;
- put the app behind HTTPS/reverse proxy before public or campus-wide production use;
- keep `.env` readable only by the service account;
- configure firewall, backups, monitoring and updates;
- avoid collecting personal information unless necessary and approved.

For production, use a managed Linux server or college VM with a reverse proxy (e.g. Nginx) and TLS. Do not expose the development server directly to the public internet.

## Search notes and limitations
- Search providers have different ranking, coverage, rate limits and response structures.
- Results are deduplicated by DOI when available, otherwise by normalized title. This is a practical first pass, not perfect entity resolution.
- The "open access" flag is provider-derived and does not guarantee a downloadable PDF or reuse rights.
- PubMed is a biomedical database; arXiv is a preprint repository; Crossref is a metadata registration agency. They are not interchangeable.
- Search year filters are applied at provider level where supported and locally for arXiv/DOAJ.
- Google Scholar has no conventional public search API. Do not scrape it in ways that violate its terms or access controls.
- Lens.org access depends on account eligibility and API terms.
- Abstracts may be missing. AI synthesis is only as reliable as the returned records and abstracts.
- Always verify bibliographic details and read full texts before citing or conducting a systematic review.

## Suggested next development steps
1. Add a proper query builder (Boolean operators, phrase searching, field-specific queries).
2. Add citation exports (RIS/BibTeX) and saved search collections.
3. Add institutional authentication and user roles.
4. Add Crossref/OpenAlex DOI enrichment and stronger duplicate resolution.
5. Add CORE/Lens/authorized Google Scholar connectors after access is confirmed.
6. Add evidence tables and a reproducible search log for systematic/scoping reviews.
