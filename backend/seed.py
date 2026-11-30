from datetime import datetime, timezone
from models import (
    db,
    Party,
    Constituency,
    Election,
    Candidate,
    CandidateElectionRecord,
    CandidateAffidavit,
    ParliamentaryRecord,
    Source,
)


def seed_database():
    """Populate initial civic dataset if database is empty."""
    if Candidate.query.first() is not None:
        return

    parties_data = [
        ("Bharatiya Janata Party", "BJP", "Lotus", "https://www.bjp.org"),
        ("Indian National Congress", "INC", "Hand", "https://www.inc.in"),
        ("Aam Aadmi Party", "AAP", "Broom", "https://aamaadmiparty.org"),
        ("All India Trinamool Congress", "AITC", "Flowers & Grass", "https://aitcofficial.org"),
        ("Samajwadi Party", "SP", "Bicycle", "https://samajwadiparty.in"),
        ("Dravida Munnetra Kazhagam", "DMK", "Rising Sun", "https://www.dmk.in"),
        ("Communist Party of India (Marxist)", "CPI(M)", "Hammer, Sickle and Star", "https://cpim.org"),
        ("Independent", "IND", "Various", None),
    ]
    parties = {}
    for name, abbr, symbol, site in parties_data:
        p = Party(party_name=name, party_abbreviation=abbr, party_symbol=symbol, official_website=site)
        db.session.add(p)
        parties[abbr] = p

    constituencies_data = [
        ("New Delhi", "Delhi", "Lok Sabha"),
        ("Kalkaji", "Delhi", "Vidhan Sabha"),
        ("Varanasi", "Uttar Pradesh", "Lok Sabha"),
        ("Lucknow", "Uttar Pradesh", "Lok Sabha"),
        ("Kolkata Dakshin", "West Bengal", "Lok Sabha"),
        ("Jadavpur", "West Bengal", "Lok Sabha"),
        ("Bengaluru South", "Karnataka", "Lok Sabha"),
        ("Thiruvananthapuram", "Kerala", "Lok Sabha"),
        ("Chennai Central", "Tamil Nadu", "Lok Sabha"),
        ("Mumbai North Central", "Maharashtra", "Lok Sabha"),
    ]
    constituencies = {}
    for name, state, ctype in constituencies_data:
        c = Constituency(constituency_name=name, state=state, constituency_type=ctype)
        db.session.add(c)
        constituencies[name] = c

    db.session.flush()

    elections = {}
    for c_name, c_obj in constituencies.items():
        if c_obj.constituency_type == "Lok Sabha":
            for yr in (2019, 2024):
                e = Election(
                    election_type="Lok Sabha",
                    election_year=yr,
                    state=c_obj.state,
                    constituency_id=c_obj.id,
                )
                db.session.add(e)
                elections[(c_name, yr)] = e
        else:
            for yr in (2020, 2025):
                e = Election(
                    election_type="Vidhan Sabha",
                    election_year=yr,
                    state=c_obj.state,
                    constituency_id=c_obj.id,
                )
                db.session.add(e)
                elections[(c_name, yr)] = e

    db.session.flush()

    candidates_seed = [
        {
            "full_name": "Arvind Kumar Sharma",
            "aliases": "अरविंद कुमार शर्मा, A. K. Sharma",
            "party": "BJP",
            "constituency": "New Delhi",
            "state": "Delhi",
            "candidate_type": "MP",
            "biography": "Public policy researcher and elected representative focusing on urban infrastructure and municipal governance.",
            "previous_offices": "Member of Parliament, Lok Sabha (2024–present)",
            "party_history": "Bharatiya Janata Party (2014–present)",
            "verification_status": "verified_official",
            "elections": [
                ("New Delhi", 2024, "BJP", "Won", 453185, 54.1),
                ("New Delhi", 2019, "BJP", "Contested", 312040, 39.8),
            ],
            "affidavit": {
                "year": 2024,
                "education": "M.A. in Political Science",
                "institution": "University of Delhi",
                "edu_year": 2004,
                "profession": "Social Worker & Policy Consultant",
                "business": "Independent consultancy (declared in Form 26)",
                "movable": "Rs 1,24,50,000",
                "immovable": "Rs 3,80,00,000",
                "total": "Rs 5,04,50,000",
                "liabilities": "Rs 42,00,000",
                "cases": [
                    {
                        "case_number": "CC/412/2021",
                        "category": "Public Assembly / Section 144 Violation",
                        "status": "Pending",
                        "convicted": False,
                        "details": "Alleged violation of prohibitory orders during a civic protest; trial pending.",
                    }
                ],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": {
                "questions": 142,
                "attendance": 88.5,
                "debates": 34,
                "committees": "Standing Committee on Urban Development",
                "period": "18th Lok Sabha (2024–2026)",
                "source_url": "https://sansad.in/ls",
            },
            "sources": [
                ("Election Commission of India (Form 26 Affidavit)", "https://affidavit.eci.gov.in/", "verified_official"),
                ("Digital Sansad - Lok Sabha Member Profile", "https://sansad.in/ls", "verified_official"),
                ("ADR / MyNeta Profile", "https://myneta.info/", "secondary_public"),
            ],
        },
        {
            "full_name": "Meera Deshmukh",
            "aliases": "मीरा देशमुख, Meera D.",
            "party": "INC",
            "constituency": "New Delhi",
            "state": "Delhi",
            "candidate_type": "Candidate",
            "biography": "Advocate practicing at the Delhi High Court with focus on consumer rights and environmental law.",
            "previous_offices": "None (First-time Lok Sabha candidate)",
            "party_history": "Indian National Congress (2016–present)",
            "verification_status": "verified_official",
            "elections": [
                ("New Delhi", 2024, "INC", "Runner-up", 374815, 44.7),
            ],
            "affidavit": {
                "year": 2024,
                "education": "LL.M.",
                "institution": "National Law University, Delhi",
                "edu_year": 2011,
                "profession": "Advocate",
                "business": "Legal practice",
                "movable": "Rs 78,20,000",
                "immovable": "Rs 1,95,00,000",
                "total": "Rs 2,73,20,000",
                "liabilities": "Rs 18,50,000",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": None,
            "sources": [
                ("Election Commission of India (Form 26 Affidavit)", "https://affidavit.eci.gov.in/", "verified_official"),
                ("ADR / MyNeta Profile", "https://myneta.info/", "secondary_public"),
            ],
        },
        {
            "full_name": "Rohan Chatterjee",
            "aliases": "রোহন চ্যাটার্জি, রোহন চট্টোপাধ্যায়",
            "party": "AITC",
            "constituency": "Kolkata Dakshin",
            "state": "West Bengal",
            "candidate_type": "MP",
            "biography": "Economist and two-term parliamentarian representing South Kolkata.",
            "previous_offices": "Member of Parliament, Lok Sabha (2019–present)",
            "party_history": "All India Trinamool Congress (2012–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Kolkata Dakshin", 2024, "AITC", "Won", 582410, 49.6),
                ("Kolkata Dakshin", 2019, "AITC", "Won", 541200, 47.5),
            ],
            "affidavit": {
                "year": 2024,
                "education": "Ph.D. in Economics",
                "institution": "Jadavpur University",
                "edu_year": 2008,
                "profession": "Professor & Public Representative",
                "business": "Academic royalties",
                "movable": "Rs 92,10,000",
                "immovable": "Rs 2,40,00,000",
                "total": "Rs 3,32,10,000",
                "liabilities": "Rs 12,00,000",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": {
                "questions": 218,
                "attendance": 91.2,
                "debates": 52,
                "committees": "Standing Committee on Finance",
                "period": "17th & 18th Lok Sabha (2019–2026)",
                "source_url": "https://sansad.in/ls",
            },
            "sources": [
                ("Election Commission of India", "https://affidavit.eci.gov.in/", "verified_official"),
                ("Digital Sansad", "https://sansad.in/ls", "verified_official"),
            ],
        },
        {
            "full_name": "Ananya Sengupta",
            "aliases": "অনন্যা সেনগুপ্ত",
            "party": "CPI(M)",
            "constituency": "Jadavpur",
            "state": "West Bengal",
            "candidate_type": "Candidate",
            "biography": "Trade union organizer and education rights activist from South 24 Parganas.",
            "previous_offices": "Municipal Councillor (2015–2020)",
            "party_history": "Communist Party of India (Marxist)",
            "verification_status": "secondary_public",
            "elections": [
                ("Jadavpur", 2024, "CPI(M)", "Contested", 248300, 19.4),
            ],
            "affidavit": {
                "year": 2024,
                "education": "M.Sc. in Physics",
                "institution": "University of Calcutta",
                "edu_year": 2013,
                "profession": "Full-time Political & Social Worker",
                "business": "None declared",
                "movable": "Rs 14,50,000",
                "immovable": "Rs 35,00,000",
                "total": "Rs 49,50,000",
                "liabilities": "Rs 0",
                "cases": [
                    {
                        "case_number": "GR/891/2022",
                        "category": "Unlawful Assembly",
                        "status": "Pending",
                        "convicted": False,
                        "details": "Pending trial related to a workers' demonstration.",
                    }
                ],
                "source_url": "https://myneta.info/",
                "verification_status": "secondary_public",
            },
            "parliament": None,
            "sources": [
                ("ADR / MyNeta Affidavit Summary", "https://myneta.info/", "secondary_public"),
            ],
        },
        {
            "full_name": "Vikramaditya Singh",
            "aliases": "विक्रमादित्य सिंह",
            "party": "SP",
            "constituency": "Varanasi",
            "state": "Uttar Pradesh",
            "candidate_type": "Candidate",
            "biography": "Agricultural entrepreneur and former state legislative member.",
            "previous_offices": "Member of Legislative Assembly, UP (2017–2022)",
            "party_history": "Samajwadi Party (2015–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Varanasi", 2024, "SP", "Runner-up", 460457, 40.7),
            ],
            "affidavit": {
                "year": 2024,
                "education": "B.Tech in Mechanical Engineering",
                "institution": "IIT (BHU) Varanasi",
                "edu_year": 2006,
                "profession": "Agriculturist & Business",
                "business": "Agri-processing unit",
                "movable": "Rs 2,15,00,000",
                "immovable": "Rs 6,40,00,000",
                "total": "Rs 8,55,00,000",
                "liabilities": "Rs 95,00,000",
                "cases": [
                    {
                        "case_number": "CR/105/2019",
                        "category": "Model Code of Conduct Violation",
                        "status": "Disposed",
                        "convicted": False,
                        "details": "Fine paid / disposed in 2021; no conviction of moral turpitude.",
                    }
                ],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": None,
            "sources": [
                ("Election Commission of India", "https://affidavit.eci.gov.in/", "verified_official"),
            ],
        },
        {
            "full_name": "Priya Nair",
            "aliases": "प्रिया नायर",
            "party": "AAP",
            "constituency": "Kalkaji",
            "state": "Delhi",
            "candidate_type": "MLA",
            "biography": "Education reformer and Member of Legislative Assembly focused on public schools and mohalla clinics.",
            "previous_offices": "Member of Legislative Assembly, Delhi (2020–present)",
            "party_history": "Aam Aadmi Party (2013–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Kalkaji", 2025, "AAP", "Won", 52140, 48.2),
                ("Kalkaji", 2020, "AAP", "Won", 55897, 52.3),
            ],
            "affidavit": {
                "year": 2025,
                "education": "M.A. in Public Administration",
                "institution": "Jawaharlal Nehru University",
                "edu_year": 2010,
                "profession": "Social Worker & Legislator",
                "business": "None declared",
                "movable": "Rs 38,40,000",
                "immovable": "Rs 85,00,000",
                "total": "Rs 1,23,40,000",
                "liabilities": "Rs 0",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": None,
            "sources": [
                ("Election Commission of India (Delhi Assembly 2025)", "https://affidavit.eci.gov.in/", "verified_official"),
            ],
        },
        {
            "full_name": "Karthik Subramanian",
            "aliases": "K. Subramanian",
            "party": "DMK",
            "constituency": "Chennai Central",
            "state": "Tamil Nadu",
            "candidate_type": "MP",
            "biography": "Member of Parliament advocating for MSMEs, port modernization, and digital public infrastructure.",
            "previous_offices": "Member of Parliament, Lok Sabha (2019–present)",
            "party_history": "Dravida Munnetra Kazhagam (2009–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Chennai Central", 2024, "DMK", "Won", 414220, 56.8),
                ("Chennai Central", 2019, "DMK", "Won", 448911, 57.1),
            ],
            "affidavit": {
                "year": 2024,
                "education": "B.E. in Computer Science",
                "institution": "Anna University",
                "edu_year": 2002,
                "profession": "Software Entrepreneur & MP",
                "business": "Technology consulting firm",
                "movable": "Rs 3,10,00,000",
                "immovable": "Rs 7,50,00,000",
                "total": "Rs 10,60,00,000",
                "liabilities": "Rs 1,10,00,000",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": {
                "questions": 176,
                "attendance": 93.4,
                "debates": 41,
                "committees": "Standing Committee on Communications and IT",
                "period": "18th Lok Sabha (2024–2026)",
                "source_url": "https://sansad.in/ls",
            },
            "sources": [
                ("Election Commission of India", "https://affidavit.eci.gov.in/", "verified_official"),
                ("Digital Sansad", "https://sansad.in/ls", "verified_official"),
            ],
        },
        {
            "full_name": "Siddharth Rao",
            "aliases": "S. Rao",
            "party": "BJP",
            "constituency": "Bengaluru South",
            "state": "Karnataka",
            "candidate_type": "MP",
            "biography": "Lawyer and MP focusing on startup policy, metro rail expansion, and lake rejuvenation.",
            "previous_offices": "Member of Parliament, Lok Sabha (2019–present)",
            "party_history": "Bharatiya Janata Party (2013–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Bengaluru South", 2024, "BJP", "Won", 750830, 58.6),
                ("Bengaluru South", 2019, "BJP", "Won", 739229, 62.2),
            ],
            "affidavit": {
                "year": 2024,
                "education": "B.A., LL.B.",
                "institution": "Bangalore University",
                "edu_year": 2012,
                "profession": "Advocate & Parliamentarian",
                "business": "None declared",
                "movable": "Rs 1,85,00,000",
                "immovable": "Rs 2,25,00,000",
                "total": "Rs 4,10,00,000",
                "liabilities": "Rs 28,00,000",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": {
                "questions": 129,
                "attendance": 86.0,
                "debates": 29,
                "committees": "Standing Committee on External Affairs",
                "period": "18th Lok Sabha (2024–2026)",
                "source_url": "https://sansad.in/ls",
            },
            "sources": [
                ("Election Commission of India", "https://affidavit.eci.gov.in/", "verified_official"),
                ("Digital Sansad", "https://sansad.in/ls", "verified_official"),
            ],
        },
        {
            "full_name": "Nandini Kulkarni",
            "aliases": "नंदिनी कुलकर्णी",
            "party": "IND",
            "constituency": "Mumbai North Central",
            "state": "Maharashtra",
            "candidate_type": "Candidate",
            "biography": "Independent civic activist campaigning on coastal road transparency and housing rights.",
            "previous_offices": "None",
            "party_history": "Independent",
            "verification_status": "awaiting_verification",
            "elections": [
                ("Mumbai North Central", 2024, "IND", "Contested", 18420, 2.1),
            ],
            "affidavit": {
                "year": 2024,
                "education": "B.Com",
                "institution": "University of Mumbai",
                "edu_year": 2014,
                "profession": "Chartered Accountant",
                "business": "Independent CA practice",
                "movable": "Rs 45,00,000",
                "immovable": "Rs 1,10,00,000",
                "total": "Rs 1,55,00,000",
                "liabilities": "Rs 15,00,000",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "awaiting_verification",
            },
            "parliament": None,
            "sources": [
                ("ECI Candidate Portal (Pending Final Audit)", "https://affidavit.eci.gov.in/", "awaiting_verification"),
            ],
        },
        {
            "full_name": "Dr. Thomas Mathew",
            "aliases": "Thomas Mathew",
            "party": "INC",
            "constituency": "Thiruvananthapuram",
            "state": "Kerala",
            "candidate_type": "MP",
            "biography": "Former diplomat and four-term parliamentarian representing Thiruvananthapuram.",
            "previous_offices": "Member of Parliament, Lok Sabha (2009–present)",
            "party_history": "Indian National Congress (2009–present)",
            "verification_status": "verified_official",
            "elections": [
                ("Thiruvananthapuram", 2024, "INC", "Won", 358155, 37.2),
                ("Thiruvananthapuram", 2019, "INC", "Won", 416131, 41.2),
            ],
            "affidavit": {
                "year": 2024,
                "education": "Ph.D. in International Relations",
                "institution": "Tufts University",
                "edu_year": 1978,
                "profession": "Author & Parliamentarian",
                "business": "Book royalties",
                "movable": "Rs 49,00,00,000",
                "immovable": "Rs 6,75,00,000",
                "total": "Rs 55,75,00,000",
                "liabilities": "Rs 0",
                "cases": [],
                "source_url": "https://affidavit.eci.gov.in/",
                "verification_status": "verified_official",
            },
            "parliament": {
                "questions": 264,
                "attendance": 89.7,
                "debates": 78,
                "committees": "Standing Committee on External Affairs (Chair)",
                "period": "18th Lok Sabha (2024–2026)",
                "source_url": "https://sansad.in/ls",
            },
            "sources": [
                ("Election Commission of India", "https://affidavit.eci.gov.in/", "verified_official"),
                ("Digital Sansad", "https://sansad.in/ls", "verified_official"),
            ],
        },
    ]

    for item in candidates_seed:
        c = Candidate(
            full_name=item["full_name"],
            aliases=item["aliases"],
            party_id=parties[item["party"]].id,
            constituency_id=constituencies[item["constituency"]].id,
            state=item["state"],
            candidate_type=item["candidate_type"],
            biography=item["biography"],
            previous_offices=item["previous_offices"],
            party_history=item["party_history"],
            verification_status=item["verification_status"],
        )
        db.session.add(c)
        db.session.flush()

        for c_name, yr, p_abbr, res, votes, pct in item["elections"]:
            er = CandidateElectionRecord(
                candidate_id=c.id,
                election_id=elections[(c_name, yr)].id,
                party_id=parties[p_abbr].id,
                election_result=res,
                vote_count=votes,
                vote_percentage=pct,
            )
            db.session.add(er)

        aff = item["affidavit"]
        db.session.add(
            CandidateAffidavit(
                candidate_id=c.id,
                election_id=elections[(item["elections"][0][0], item["elections"][0][1])].id,
                declaration_year=aff["year"],
                education=aff["education"],
                education_institution=aff["institution"],
                education_year=aff["edu_year"],
                profession=aff["profession"],
                business_interests=aff["business"],
                movable_assets=aff["movable"],
                immovable_assets=aff["immovable"],
                declared_assets=aff["total"],
                declared_liabilities=aff["liabilities"],
                declared_criminal_cases=aff["cases"],
                source_url=aff["source_url"],
                verification_status=aff["verification_status"],
            )
        )

        if item["parliament"]:
            p_rec = item["parliament"]
            db.session.add(
                ParliamentaryRecord(
                    candidate_id=c.id,
                    questions_asked=p_rec["questions"],
                    attendance_percentage=p_rec["attendance"],
                    debates_participated=p_rec["debates"],
                    committee_information=p_rec["committees"],
                    reporting_period=p_rec["period"],
                    source_url=p_rec["source_url"],
                )
            )

        for s_name, s_url, s_type in item["sources"]:
            db.session.add(
                Source(
                    candidate_id=c.id,
                    source_name=s_name,
                    source_url=s_url,
                    source_type=s_type,
                    last_verified_at=datetime.now(timezone.utc),
                )
            )

    db.session.commit()
