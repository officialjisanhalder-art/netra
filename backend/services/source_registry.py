import time
from datetime import datetime, timezone
import requests
from models import db, SourceRegistry


DEFAULT_SOURCES = [
    {
        "code": "eci_portal",
        "name": "Election Commission of India",
        "base_url": "https://www.eci.gov.in/",
        "terms_url": "https://www.eci.gov.in/terms-and-conditions",
        "source_tier": "primary_official",
        "source_category": "eci",
        "geographic_coverage": "All 28 States & 8 Union Territories",
        "election_coverage": "Lok Sabha, Vidhan Sabha, Rajya Sabha, By-elections",
        "available_fields": "Results, statistical reports, party symbols, schedules",
        "data_format": "html/pdf",
        "reliability_score": 1.0,
        "license_info": "Official Government Public Record",
        "access_method": "adapter_pending_authorization",
        "enabled": False,
        "sync_frequency": "daily",
        "rate_limit_rpm": 6,
        "notes": "Official ECI portal. Statistical reports ingested via open ECI-mapped archives (in-rolls/TCPD).",
    },
    {
        "code": "eci_affidavit",
        "name": "ECI Candidate Affidavit Portal (Suvidha / Form 26)",
        "base_url": "https://affidavit.eci.gov.in/",
        "terms_url": "https://affidavit.eci.gov.in/",
        "source_tier": "primary_official",
        "source_category": "affidavits",
        "geographic_coverage": "All 28 States & 8 Union Territories",
        "election_coverage": "2019–Present Lok Sabha & Assembly",
        "available_fields": "Sworn Form 26 affidavits, assets, liabilities, criminal cases, education",
        "data_format": "html/pdf",
        "reliability_score": 1.0,
        "license_info": "Official Sworn Election Filing",
        "access_method": "adapter_pending_authorization",
        "enabled": False,
        "sync_frequency": "election_period",
        "rate_limit_rpm": 6,
        "notes": "Authoritative Form 26 portal; respects session/CAPTCHA controls without bypass.",
    },
    {
        "code": "eci_old_affidavits",
        "name": "ECI Historical Candidate Affidavits Archive",
        "base_url": "https://old.eci.gov.in/candidate-political-parties/link-to-candidate-affidavits/",
        "terms_url": "https://old.eci.gov.in/",
        "source_tier": "primary_official",
        "source_category": "affidavits",
        "geographic_coverage": "All India",
        "election_coverage": "2004–2019 Historical Elections",
        "available_fields": "Archived scanned Form 26 PDFs",
        "data_format": "pdf",
        "reliability_score": 1.0,
        "license_info": "Official Government Archive",
        "access_method": "adapter_pending_authorization",
        "enabled": False,
        "sync_frequency": "monthly",
        "rate_limit_rpm": 6,
        "notes": "Historical affidavit links.",
    },
    {
        "code": "lok_sabha",
        "name": "Digital Sansad — Lok Sabha Official Records",
        "base_url": "https://sansad.in/ls",
        "terms_url": "https://sansad.in/ls",
        "source_tier": "primary_official",
        "source_category": "parliament",
        "geographic_coverage": "All India (543 Parliamentary Constituencies)",
        "election_coverage": "1st–18th Lok Sabha",
        "available_fields": "Member bios, questions, debates, attendance, committees",
        "data_format": "html/json",
        "reliability_score": 1.0,
        "license_info": "Official Parliament of India Portal",
        "access_method": "official_api",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 12,
        "notes": "Official Lok Sabha records.",
    },
    {
        "code": "rajya_sabha",
        "name": "Digital Sansad — Rajya Sabha Official Records",
        "base_url": "https://sansad.in/rs",
        "terms_url": "https://sansad.in/rs",
        "source_tier": "primary_official",
        "source_category": "parliament",
        "geographic_coverage": "All States & Nominated Members",
        "election_coverage": "1952–Present Rajya Sabha",
        "available_fields": "Member terms, state, nominated status, debates, questions",
        "data_format": "html/json",
        "reliability_score": 1.0,
        "license_info": "Official Parliament of India Portal",
        "access_method": "official_api",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 12,
        "notes": "Official Rajya Sabha records.",
    },
    {
        "code": "prs_india",
        "name": "PRS Legislative Research (MP/MLA Track)",
        "base_url": "https://prsindia.org/",
        "terms_url": "https://prsindia.org/terms-of-use",
        "source_tier": "secondary_public",
        "source_category": "parliament",
        "geographic_coverage": "All India & State Legislatures",
        "election_coverage": "14th–18th Lok Sabha, Rajya Sabha, State Assemblies",
        "available_fields": "Attendance %, questions, debates, private member bills",
        "data_format": "html",
        "reliability_score": 0.95,
        "license_info": "Open Civic Research Attribution",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 10,
        "notes": "Public parliamentary performance summaries.",
    },
    {
        "code": "myneta_adr",
        "name": "MyNeta / Association for Democratic Reforms (ADR)",
        "base_url": "https://www.myneta.info/",
        "terms_url": "https://www.myneta.info/",
        "source_tier": "secondary_public",
        "source_category": "affidavits",
        "geographic_coverage": "All 28 States & UTs",
        "election_coverage": "2004–2026 Lok Sabha & Assembly",
        "available_fields": "Assets, liabilities, education, profession, criminal cases",
        "data_format": "html",
        "reliability_score": 0.94,
        "license_info": "Open Data Repository of ADR (non-commercial attribution)",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 12,
        "notes": "Polite on-demand Form 26 summary lookup respecting robots.txt.",
    },
    {
        "code": "in_rolls_ge_2024",
        "name": "ECI Results Archive (in-rolls) — 2024 Lok Sabha",
        "base_url": "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/GE_2024.csv.gz",
        "terms_url": "https://github.com/in-rolls/eci_results/blob/main/LICENSE",
        "source_tier": "secondary_public",
        "source_category": "research_archive",
        "geographic_coverage": "All 28 States & 8 UTs",
        "election_coverage": "2024 Lok Sabha General Election",
        "available_fields": "Candidate, party, constituency, votes, vote share %, margin, deposit lost",
        "data_format": "csv.gz",
        "reliability_score": 0.96,
        "license_info": "MIT / Open ECI Statistical Reports",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 20,
        "notes": "Complete 2024 Lok Sabha candidate-level dataset mapped from ECI reports.",
    },
    {
        "code": "in_rolls_ae_2023_2026",
        "name": "ECI Results Archive (in-rolls) — 2023–2026 State Assemblies",
        "base_url": "https://raw.githubusercontent.com/in-rolls/eci_results/main/data/release/AE_2023_2026.csv.gz",
        "terms_url": "https://github.com/in-rolls/eci_results/blob/main/LICENSE",
        "source_tier": "secondary_public",
        "source_category": "assembly",
        "geographic_coverage": "Multi-State Assemblies (2023–2026)",
        "election_coverage": "2023–2026 Vidhan Sabha & By-elections",
        "available_fields": "Candidate, party, assembly constituency, votes, vote share %, margin",
        "data_format": "csv.gz",
        "reliability_score": 0.96,
        "license_info": "MIT / Open ECI Statistical Reports",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "weekly",
        "rate_limit_rpm": 20,
        "notes": "Recent State Assembly candidate-level ECI results.",
    },
    {
        "code": "tcpd_ge_all_states",
        "name": "Ashoka TCPD Lok Dhaba — All States General Elections (1962–2019)",
        "base_url": "https://raw.githubusercontent.com/tcpd/tcpd-ld-data-archive/main/downloads/All_States/All_States_GE.csv.gz",
        "terms_url": "https://github.com/tcpd/tcpd-ld-data-archive",
        "source_tier": "secondary_public",
        "source_category": "research_archive",
        "geographic_coverage": "All 28 States & 8 UTs",
        "election_coverage": "1962–2019 Lok Sabha (91,669+ candidate records)",
        "available_fields": "pid, candidate, party, constituency, votes, margin, education, profession",
        "data_format": "csv.gz",
        "reliability_score": 0.97,
        "license_info": "Academic Open Research Archive (TCPD)",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "monthly",
        "rate_limit_rpm": 10,
        "notes": "Authoritative historical Lok Sabha candidate & pid identity archive.",
    },
    {
        "code": "tcpd_ae_all_states",
        "name": "Ashoka TCPD Lok Dhaba — All States Assembly Elections (1962–2022)",
        "base_url": "https://raw.githubusercontent.com/tcpd/tcpd-ld-data-archive/main/downloads/All_States/All_States_AE.csv.gz",
        "terms_url": "https://github.com/tcpd/tcpd-ld-data-archive",
        "source_tier": "secondary_public",
        "source_category": "assembly",
        "geographic_coverage": "All Indian States & UTs",
        "election_coverage": "1962–2022 Vidhan Sabha (350,000+ candidate records)",
        "available_fields": "pid, candidate, party, assembly constituency, votes, margin, education, profession",
        "data_format": "csv.gz",
        "reliability_score": 0.97,
        "license_info": "Academic Open Research Archive (TCPD)",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "monthly",
        "rate_limit_rpm": 10,
        "notes": "Complete historical State Assembly (MLA) candidate & pid dataset.",
    },
    {
        "code": "tcpd_rajya_sabha",
        "name": "Ashoka TCPD — Rajya Sabha Members Dataset (1952–2022)",
        "base_url": "https://raw.githubusercontent.com/tcpd/rs-data-release/main/TCPD_RSD_1.30_1952_20-07-2022_release.csv",
        "terms_url": "https://github.com/tcpd/rs-data-release",
        "source_tier": "secondary_public",
        "source_category": "parliament",
        "geographic_coverage": "All States & Nominated Rajya Sabha Seats",
        "election_coverage": "1952–2022 Rajya Sabha Terms",
        "available_fields": "Member name, party, state, nominated, education, profession, positions held, dates",
        "data_format": "csv",
        "reliability_score": 0.97,
        "license_info": "Academic Open Research Archive (TCPD)",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "monthly",
        "rate_limit_rpm": 10,
        "notes": "Comprehensive historical Rajya Sabha MP dataset including nominated members.",
    },
    {
        "code": "datameet_myneta_affidavits",
        "name": "DataMeet — Indian Election Candidate Affidavits (2004, 2009, 2014)",
        "base_url": "https://raw.githubusercontent.com/datameet/india-election-data/master/affidavits/myneta.2014.csv",
        "terms_url": "https://github.com/datameet/india-election-data",
        "source_tier": "secondary_public",
        "source_category": "affidavits",
        "geographic_coverage": "All India",
        "election_coverage": "2004, 2009, 2014 Lok Sabha Affidavits",
        "available_fields": "Candidate, constituency, criminal cases, education, assets, liabilities",
        "data_format": "csv",
        "reliability_score": 0.94,
        "license_info": "Open DataMeet Community Archive",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "monthly",
        "rate_limit_rpm": 15,
        "notes": "Machine-readable Form 26 asset/criminal/education datasets.",
    },
    {
        "code": "wikidata_india",
        "name": "Wikidata & Wikipedia — Indian Politicians, CMs, Ministers & Governors",
        "base_url": "https://query.wikidata.org/sparql",
        "terms_url": "https://www.wikidata.org/wiki/Wikidata:Licensing",
        "source_tier": "secondary_public",
        "source_category": "research_archive",
        "geographic_coverage": "All 28 States & 8 UTs",
        "election_coverage": "Historical & Current MPs, MLAs, MLCs, Ministers, Governors",
        "available_fields": "QID, multilingual aliases (HI/BN), offices, party, portrait URL, bio",
        "data_format": "sparql/json",
        "reliability_score": 0.9,
        "license_info": "CC0 1.0 Public Domain (Wikidata) / CC-BY-SA",
        "access_method": "open_dataset",
        "enabled": True,
        "sync_frequency": "daily",
        "rate_limit_rpm": 20,
        "notes": "27,000+ Indian public political figures with multilingual aliases and official portraits.",
    },
]


def ensure_default_sources():
    """Register or update default Indian civic data sources in SourceRegistry."""
    for item in DEFAULT_SOURCES:
        existing = SourceRegistry.query.filter_by(code=item["code"]).first()
        if not existing:
            db.session.add(SourceRegistry(**item))
        else:
            for k in (
                "source_category",
                "geographic_coverage",
                "election_coverage",
                "available_fields",
                "data_format",
                "reliability_score",
                "license_info",
            ):
                if getattr(existing, k, None) is None and k in item:
                    setattr(existing, k, item[k])
    db.session.commit()


def discover_online_sources() -> dict[str, int]:
    """
    Dynamically inspect open GitHub civic-data repositories for any newly published
    Indian election CSV/JSON datasets and register them in SourceRegistry.
    """
    ensure_default_sources()
    headers = {"User-Agent": "NETRA-Discovery/1.0"}
    discovered = 0
    repos = [
        ("in-rolls/eci_results", "data/release", "in_rolls"),
        ("datameet/india-election-data", "affidavits", "datameet"),
    ]
    for repo, subdir, prefix in repos:
        try:
            resp = requests.get(
                f"https://api.github.com/repos/{repo}/contents/{subdir}",
                headers=headers,
                timeout=8,
            )
            if resp.status_code != 200:
                continue
            for entry in resp.json():
                name = entry.get("name", "")
                dl_url = entry.get("download_url")
                if not dl_url or not (name.endswith(".csv") or name.endswith(".csv.gz")):
                    continue
                code = f"{prefix}_{name.split('.')[0].lower()}"[:58]
                if not SourceRegistry.query.filter_by(code=code).first():
                    db.session.add(
                        SourceRegistry(
                            code=code,
                            name=f"Discovered Dataset: {repo} / {name}",
                            base_url=dl_url,
                            terms_url=f"https://github.com/{repo}",
                            source_tier="secondary_public",
                            source_category="research_archive",
                            geographic_coverage="India",
                            election_coverage=name,
                            available_fields="Candidate / Election / Affidavit columns",
                            data_format="csv.gz" if name.endswith(".gz") else "csv",
                            reliability_score=0.93,
                            license_info="Open Civic Research Repository",
                            access_method="open_dataset",
                            enabled=True,
                            sync_frequency="weekly",
                            rate_limit_rpm=15,
                            notes=f"Auto-discovered from {repo}/{subdir}",
                        )
                    )
                    discovered += 1
        except requests.RequestException:
            continue

    db.session.commit()
    return {"newly_registered": discovered, "total_sources": SourceRegistry.query.count()}


def check_source_health(source: SourceRegistry, timeout_sec: float = 5.0) -> SourceRegistry:
    """Perform a polite, non-intrusive HTTP HEAD/GET check on a configured source."""
    headers = {"User-Agent": "NETRA-CivicBot/1.0 (+https://github.com/civic-tech)"}
    start = time.monotonic()
    try:
        resp = requests.head(source.base_url, headers=headers, timeout=timeout_sec, allow_redirects=True)
        if resp.status_code in (405, 403):
            resp = requests.get(source.base_url, headers=headers, timeout=timeout_sec, allow_redirects=True, stream=True)
            resp.close()
        latency = int((time.monotonic() - start) * 1000)
        source.last_http_status = resp.status_code
        source.last_latency_ms = latency
        if 200 <= resp.status_code < 400:
            source.last_health_status = "healthy"
        elif resp.status_code in (403, 429):
            source.last_health_status = "gated"
        else:
            source.last_health_status = "degraded"
    except requests.RequestException:
        source.last_http_status = None
        source.last_latency_ms = None
        source.last_health_status = "unreachable"

    source.last_checked_at = datetime.now(timezone.utc)
    db.session.commit()
    return source
