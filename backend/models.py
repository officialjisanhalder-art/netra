from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class Party(db.Model):
    __tablename__ = "parties"

    id = db.Column(db.Integer, primary_key=True)
    party_name = db.Column(db.String(160), nullable=False, unique=True)
    party_abbreviation = db.Column(db.String(32), nullable=False, index=True)
    party_symbol = db.Column(db.String(120), nullable=True)
    official_website = db.Column(db.String(255), nullable=True)

    candidates = db.relationship("Candidate", back_populates="party")

    def to_dict(self):
        return {
            "id": self.id,
            "party_name": self.party_name,
            "party_abbreviation": self.party_abbreviation,
            "party_symbol": self.party_symbol,
            "official_website": self.official_website,
        }


class Constituency(db.Model):
    __tablename__ = "constituencies"

    id = db.Column(db.Integer, primary_key=True)
    constituency_name = db.Column(db.String(160), nullable=False, index=True)
    state = db.Column(db.String(100), nullable=False, index=True)
    constituency_type = db.Column(db.String(40), nullable=False)  # Lok Sabha, Vidhan Sabha, Municipal

    candidates = db.relationship("Candidate", back_populates="constituency")
    elections = db.relationship("Election", back_populates="constituency")

    def to_dict(self):
        return {
            "id": self.id,
            "constituency_name": self.constituency_name,
            "state": self.state,
            "constituency_type": self.constituency_type,
        }


class Election(db.Model):
    __tablename__ = "elections"

    id = db.Column(db.Integer, primary_key=True)
    election_type = db.Column(db.String(80), nullable=False)  # Lok Sabha, Vidhan Sabha, etc.
    election_year = db.Column(db.Integer, nullable=False, index=True)
    state = db.Column(db.String(100), nullable=False)
    constituency_id = db.Column(db.Integer, db.ForeignKey("constituencies.id"), nullable=False)

    constituency = db.relationship("Constituency", back_populates="elections")
    records = db.relationship("CandidateElectionRecord", back_populates="election")

    def to_dict(self):
        return {
            "id": self.id,
            "election_type": self.election_type,
            "election_year": self.election_year,
            "state": self.state,
            "constituency_id": self.constituency_id,
            "constituency_name": self.constituency.constituency_name if self.constituency else None,
        }


class Candidate(db.Model):
    __tablename__ = "candidates"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(180), nullable=False, index=True)
    external_pid = db.Column(db.String(100), nullable=True, index=True)  # TCPD pid / Wikidata QID
    aliases = db.Column(db.Text, nullable=True)  # Comma-separated transliterations (Hindi/Bengali/English)
    gender = db.Column(db.String(20), nullable=True)
    party_id = db.Column(db.Integer, db.ForeignKey("parties.id"), nullable=True, index=True)
    constituency_id = db.Column(db.Integer, db.ForeignKey("constituencies.id"), nullable=True, index=True)
    state = db.Column(db.String(100), nullable=False, index=True)
    candidate_type = db.Column(db.String(60), nullable=False, index=True)  # MP, MLA, MLC, Minister, Candidate
    role_category = db.Column(
        db.String(60), nullable=False, default="candidate", server_default="candidate", index=True
    )  # elected_representative, candidate, appointed_official, party_office_holder
    house = db.Column(db.String(60), nullable=True, index=True)  # Lok Sabha, Rajya Sabha, Vidhan Sabha, Vidhan Parishad
    is_current = db.Column(db.Boolean, nullable=False, default=False, server_default="0", index=True)
    photograph_url = db.Column(db.String(500), nullable=True)
    biography = db.Column(db.Text, nullable=True)
    previous_offices = db.Column(db.Text, nullable=True)
    party_history = db.Column(db.Text, nullable=True)
    verification_status = db.Column(
        db.String(40), nullable=False, default="verified_official"
    )  # verified_official, secondary_public, awaiting_verification
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    party = db.relationship("Party", back_populates="candidates")
    constituency = db.relationship("Constituency", back_populates="candidates")
    election_records = db.relationship(
        "CandidateElectionRecord",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="desc(CandidateElectionRecord.id)",
    )
    affidavits = db.relationship(
        "CandidateAffidavit",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="desc(CandidateAffidavit.declaration_year)",
    )
    parliamentary_records = db.relationship(
        "ParliamentaryRecord",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="desc(ParliamentaryRecord.id)",
    )
    sources = db.relationship(
        "Source",
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="desc(Source.last_verified_at)",
    )

    def to_summary_dict(self):
        latest_affidavit = self.affidavits[0] if self.affidavits else None
        election_years = [
            er.election.election_year
            for er in self.election_records
            if er.election and er.election.election_year
        ]
        latest_year = (
            max(election_years)
            if election_years
            else (latest_affidavit.declaration_year if latest_affidavit else None)
        )
        return {
            "id": self.id,
            "full_name": self.full_name,
            "party": self.party.to_dict() if self.party else None,
            "constituency": self.constituency.to_dict() if self.constituency else None,
            "state": self.state,
            "candidate_type": self.candidate_type,
            "photograph_url": self.photograph_url,
            "verification_status": self.verification_status,
            "latest_election_year": latest_year,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def to_report_card_dict(self):
        latest_affidavit = self.affidavits[0] if self.affidavits else None
        latest_parl = self.parliamentary_records[0] if self.parliamentary_records else None
        edu_records = CandidateEducation.query.filter_by(candidate_id=self.id).all()
        return {
            **self.to_summary_dict(),
            "aliases": [a.strip() for a in (self.aliases or "").split(",") if a.strip()],
            "biography": self.biography,
            "previous_offices": self.previous_offices,
            "party_history": self.party_history,
            "latest_affidavit": latest_affidavit.to_dict() if latest_affidavit else None,
            "affidavits": [a.to_dict() for a in self.affidavits],
            "education_records": [
                {
                    "id": e.id,
                    "qualification": e.qualification,
                    "institution": e.institution,
                    "qualification_year": e.qualification_year,
                    "source_url": e.source_url,
                }
                for e in edu_records
            ],
            "parliamentary_record": latest_parl.to_dict() if latest_parl else None,
            "parliamentary_records": [p.to_dict() for p in self.parliamentary_records],
            "election_records": [e.to_dict() for e in self.election_records],
            "sources": [s.to_dict() for s in self.sources],
        }


class CandidateElectionRecord(db.Model):
    __tablename__ = "candidate_election_records"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    election_id = db.Column(db.Integer, db.ForeignKey("elections.id"), nullable=False, index=True)
    party_id = db.Column(db.Integer, db.ForeignKey("parties.id"), nullable=True, index=True)
    election_result = db.Column(db.String(60), nullable=True)  # Won, Runner-up, Contested, Rejected, Withdrawn
    position = db.Column(db.Integer, nullable=True)
    vote_count = db.Column(db.Integer, nullable=True)
    vote_percentage = db.Column(db.Float, nullable=True)
    margin = db.Column(db.Integer, nullable=True)
    margin_percentage = db.Column(db.Float, nullable=True)
    deposit_lost = db.Column(db.String(20), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)

    candidate = db.relationship("Candidate", back_populates="election_records")
    election = db.relationship("Election", back_populates="records")
    party = db.relationship("Party")

    def to_dict(self):
        return {
            "id": self.id,
            "election_id": self.election_id,
            "election_type": self.election.election_type if self.election else None,
            "election_year": self.election.election_year if self.election else None,
            "constituency_name": (
                self.election.constituency.constituency_name
                if self.election and self.election.constituency
                else None
            ),
            "state": self.election.state if self.election else None,
            "party_name": self.party.party_name if self.party else None,
            "party_abbreviation": self.party.party_abbreviation if self.party else None,
            "election_result": self.election_result,
            "vote_count": self.vote_count,
            "vote_percentage": self.vote_percentage,
        }


class CandidateAffidavit(db.Model):
    __tablename__ = "candidate_affidavits"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    election_id = db.Column(db.Integer, db.ForeignKey("elections.id"), nullable=True)
    declaration_year = db.Column(db.Integer, nullable=False)
    education = db.Column(db.String(200), nullable=True)
    education_institution = db.Column(db.String(200), nullable=True)
    education_year = db.Column(db.Integer, nullable=True)
    profession = db.Column(db.String(200), nullable=True)
    business_interests = db.Column(db.Text, nullable=True)
    movable_assets = db.Column(db.String(100), nullable=True)
    immovable_assets = db.Column(db.String(100), nullable=True)
    declared_assets = db.Column(db.String(100), nullable=True)
    declared_liabilities = db.Column(db.String(100), nullable=True)
    declared_criminal_cases = db.Column(db.JSON, nullable=True)  # list of dicts
    source_url = db.Column(db.String(500), nullable=True)
    verification_status = db.Column(db.String(40), nullable=False, default="verified_official")

    candidate = db.relationship("Candidate", back_populates="affidavits")
    election = db.relationship("Election")

    def to_dict(self):
        cases = self.declared_criminal_cases or []
        pending_count = sum(1 for c in cases if c.get("status", "").lower() == "pending")
        convicted_count = sum(1 for c in cases if c.get("convicted") is True)
        return {
            "id": self.id,
            "election_id": self.election_id,
            "declaration_year": self.declaration_year,
            "education": self.education,
            "education_institution": self.education_institution,
            "education_year": self.education_year,
            "profession": self.profession,
            "business_interests": self.business_interests,
            "movable_assets": self.movable_assets,
            "immovable_assets": self.immovable_assets,
            "declared_assets": self.declared_assets,
            "declared_liabilities": self.declared_liabilities,
            "declared_criminal_cases": cases,
            "criminal_case_summary": {
                "total_declared": len(cases),
                "pending_count": pending_count,
                "convicted_count": convicted_count,
            },
            "source_url": self.source_url,
            "verification_status": self.verification_status,
        }


class ParliamentaryRecord(db.Model):
    __tablename__ = "parliamentary_records"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    questions_asked = db.Column(db.Integer, nullable=True)
    attendance_percentage = db.Column(db.Float, nullable=True)
    debates_participated = db.Column(db.Integer, nullable=True)
    committee_information = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    reporting_period = db.Column(db.String(100), nullable=True)

    candidate = db.relationship("Candidate", back_populates="parliamentary_records")

    def to_dict(self):
        return {
            "id": self.id,
            "questions_asked": self.questions_asked,
            "attendance_percentage": self.attendance_percentage,
            "debates_participated": self.debates_participated,
            "committee_information": self.committee_information,
            "source_url": self.source_url,
            "reporting_period": self.reporting_period,
        }


class Source(db.Model):
    __tablename__ = "sources"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    source_name = db.Column(db.String(200), nullable=False)
    source_url = db.Column(db.String(500), nullable=False)
    source_document_url = db.Column(db.String(500), nullable=True)
    source_type = db.Column(
        db.String(40), nullable=False, default="verified_official"
    )  # verified_official, secondary_public, awaiting_verification
    publication_year = db.Column(db.Integer, nullable=True)
    date_fetched = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_verified_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    extraction_confidence = db.Column(db.Float, nullable=True, default=1.0)
    data_version = db.Column(db.Integer, nullable=False, default=1)

    candidate = db.relationship("Candidate", back_populates="sources")

    def to_dict(self):
        return {
            "id": self.id,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "source_document_url": self.source_document_url,
            "source_type": self.source_type,
            "publication_year": self.publication_year,
            "date_fetched": self.date_fetched.isoformat() if self.date_fetched else None,
            "last_verified_at": self.last_verified_at.isoformat() if self.last_verified_at else None,
            "extraction_confidence": self.extraction_confidence,
            "data_version": self.data_version,
        }


class MatchFeedback(db.Model):
    __tablename__ = "match_feedback"

    id = db.Column(db.Integer, primary_key=True)
    extracted_text = db.Column(db.Text, nullable=True)
    suggested_candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True)
    correct_candidate_name = db.Column(db.String(180), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(40), default="open", nullable=False)  # open, resolved
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "extracted_text": self.extracted_text,
            "suggested_candidate_id": self.suggested_candidate_id,
            "correct_candidate_name": self.correct_candidate_name,
            "notes": self.notes,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(60), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=True)
    actor = db.Column(db.String(100), default="admin", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "details": self.details,
            "actor": self.actor,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CandidateAsset(db.Model):
    __tablename__ = "candidate_assets"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    affidavit_id = db.Column(db.Integer, db.ForeignKey("candidate_affidavits.id"), nullable=True)
    declaration_year = db.Column(db.Integer, nullable=False)
    asset_type = db.Column(db.String(60), nullable=False)  # movable, immovable, total
    amount_display = db.Column(db.String(100), nullable=False)
    amount_inr = db.Column(db.BigInteger, nullable=True)
    declared_income = db.Column(db.String(100), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class CandidateLiability(db.Model):
    __tablename__ = "candidate_liabilities"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    affidavit_id = db.Column(db.Integer, db.ForeignKey("candidate_affidavits.id"), nullable=True)
    declaration_year = db.Column(db.Integer, nullable=False)
    liability_type = db.Column(db.String(100), nullable=False, default="Total Declared Liabilities")
    amount_display = db.Column(db.String(100), nullable=False)
    amount_inr = db.Column(db.BigInteger, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class CandidateCriminalCase(db.Model):
    __tablename__ = "candidate_criminal_cases"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    affidavit_id = db.Column(db.Integer, db.ForeignKey("candidate_affidavits.id"), nullable=True)
    declaration_year = db.Column(db.Integer, nullable=False)
    case_number = db.Column(db.String(120), nullable=True)
    category = db.Column(db.String(200), nullable=True)
    legal_status = db.Column(db.String(60), nullable=False, default="Pending")  # Allegation, Pending, Disposed, Convicted
    convicted = db.Column(db.Boolean, nullable=False, default=False)
    details = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class CandidateEducation(db.Model):
    __tablename__ = "candidate_education"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    affidavit_id = db.Column(db.Integer, db.ForeignKey("candidate_affidavits.id"), nullable=True)
    qualification = db.Column(db.String(200), nullable=False)
    institution = db.Column(db.String(200), nullable=True)
    qualification_year = db.Column(db.Integer, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class LegislativeRecord(db.Model):
    """Equivalent legislative performance records for State Assembly (MLA) members."""
    __tablename__ = "legislative_records"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    assembly_name = db.Column(db.String(160), nullable=False)
    term_period = db.Column(db.String(100), nullable=True)
    questions_asked = db.Column(db.Integer, nullable=True)
    attendance_percentage = db.Column(db.Float, nullable=True)
    debates_participated = db.Column(db.Integer, nullable=True)
    committee_information = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "assembly_name": self.assembly_name,
            "term_period": self.term_period,
            "questions_asked": self.questions_asked,
            "attendance_percentage": self.attendance_percentage,
            "debates_participated": self.debates_participated,
            "committee_information": self.committee_information,
            "source_url": self.source_url,
        }


class SourceRegistry(db.Model):
    """Configured online civic data sources with permitted access method & health tracking."""
    __tablename__ = "source_registry"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(60), nullable=False, unique=True)
    name = db.Column(db.String(180), nullable=False)
    base_url = db.Column(db.String(500), nullable=False)
    terms_url = db.Column(db.String(500), nullable=True)
    source_tier = db.Column(db.String(40), nullable=False)  # primary_official, secondary_public
    source_category = db.Column(db.String(60), nullable=True)  # eci, parliament, assembly, research_archive, affidavits
    geographic_coverage = db.Column(db.String(160), nullable=True)
    election_coverage = db.Column(db.String(160), nullable=True)
    available_fields = db.Column(db.Text, nullable=True)
    data_format = db.Column(db.String(40), nullable=True)  # csv, json, html, pdf, sparql
    reliability_score = db.Column(db.Float, nullable=True, default=0.9)
    license_info = db.Column(db.String(200), nullable=True)
    access_method = db.Column(
        db.String(60), nullable=False
    )  # official_api, open_dataset, rss_feed, adapter_pending_authorization
    enabled = db.Column(db.Boolean, nullable=False, default=False)
    sync_frequency = db.Column(db.String(40), nullable=False, default="daily")  # daily, weekly, monthly, election_period
    rate_limit_rpm = db.Column(db.Integer, nullable=False, default=10)
    last_health_status = db.Column(db.String(40), nullable=True)  # healthy, degraded, unreachable, gated
    last_http_status = db.Column(db.Integer, nullable=True)
    last_latency_ms = db.Column(db.Integer, nullable=True)
    last_checked_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_synced_at = db.Column(db.DateTime(timezone=True), nullable=True)
    notes = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "base_url": self.base_url,
            "terms_url": self.terms_url,
            "source_tier": self.source_tier,
            "access_method": self.access_method,
            "enabled": self.enabled,
            "sync_frequency": self.sync_frequency,
            "rate_limit_rpm": self.rate_limit_rpm,
            "last_health_status": self.last_health_status,
            "last_http_status": self.last_http_status,
            "last_latency_ms": self.last_latency_ms,
            "last_checked_at": self.last_checked_at.isoformat() if self.last_checked_at else None,
            "last_synced_at": self.last_synced_at.isoformat() if self.last_synced_at else None,
            "notes": self.notes,
        }


class SourceDocument(db.Model):
    """Downloaded or ingested source documents with SHA-256 deduplication."""
    __tablename__ = "source_documents"

    id = db.Column(db.Integer, primary_key=True)
    source_registry_id = db.Column(db.Integer, db.ForeignKey("source_registry.id"), nullable=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True, index=True)
    document_title = db.Column(db.String(255), nullable=False)
    document_url = db.Column(db.String(500), nullable=False)
    document_type = db.Column(db.String(40), nullable=False)  # pdf, html, csv, json
    content_hash = db.Column(db.String(64), nullable=False, index=True)
    publication_year = db.Column(db.Integer, nullable=True)
    date_fetched = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    date_last_verified = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    verification_status = db.Column(db.String(40), nullable=False, default="verified_official")
    extraction_confidence = db.Column(db.Float, nullable=True, default=1.0)
    data_version = db.Column(db.Integer, nullable=False, default=1)

    def to_dict(self):
        return {
            "id": self.id,
            "source_registry_id": self.source_registry_id,
            "candidate_id": self.candidate_id,
            "document_title": self.document_title,
            "document_url": self.document_url,
            "document_type": self.document_type,
            "content_hash": self.content_hash,
            "publication_year": self.publication_year,
            "date_fetched": self.date_fetched.isoformat() if self.date_fetched else None,
            "date_last_verified": self.date_last_verified.isoformat() if self.date_last_verified else None,
            "verification_status": self.verification_status,
            "extraction_confidence": self.extraction_confidence,
            "data_version": self.data_version,
        }


class DataSyncJob(db.Model):
    __tablename__ = "data_sync_jobs"

    id = db.Column(db.Integer, primary_key=True)
    source_code = db.Column(db.String(60), nullable=False, index=True)
    trigger_type = db.Column(db.String(40), nullable=False, default="manual")  # manual, scheduled, import
    status = db.Column(db.String(40), nullable=False, default="queued")  # queued, running, completed, failed
    retry_count = db.Column(db.Integer, nullable=False, default=0)
    items_discovered = db.Column(db.Integer, nullable=False, default=0)
    items_created = db.Column(db.Integer, nullable=False, default=0)
    items_updated = db.Column(db.Integer, nullable=False, default=0)
    items_skipped = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text, nullable=True)
    started_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "source_code": self.source_code,
            "trigger_type": self.trigger_type,
            "status": self.status,
            "retry_count": self.retry_count,
            "items_discovered": self.items_discovered,
            "items_created": self.items_created,
            "items_updated": self.items_updated,
            "items_skipped": self.items_skipped,
            "error_message": self.error_message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class DataChangeHistory(db.Model):
    __tablename__ = "data_change_history"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True, index=True)
    table_name = db.Column(db.String(80), nullable=False)
    record_id = db.Column(db.Integer, nullable=True)
    change_type = db.Column(db.String(40), nullable=False)  # insert, update, merge, verify
    field_name = db.Column(db.String(100), nullable=True)
    old_value = db.Column(db.Text, nullable=True)
    new_value = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    changed_by = db.Column(db.String(100), nullable=False, default="sync_engine")
    changed_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "candidate_id": self.candidate_id,
            "table_name": self.table_name,
            "record_id": self.record_id,
            "change_type": self.change_type,
            "field_name": self.field_name,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "source_url": self.source_url,
            "changed_by": self.changed_by,
            "changed_at": self.changed_at.isoformat() if self.changed_at else None,
        }


class PoliticalPromise(db.Model):
    __tablename__ = "political_promises"

    id = db.Column(db.Integer, primary_key=True)
    politician_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True, index=True)
    party_id = db.Column(db.Integer, db.ForeignKey("parties.id"), nullable=True, index=True)
    election_id = db.Column(db.Integer, db.ForeignKey("elections.id"), nullable=True)
    constituency_id = db.Column(db.Integer, db.ForeignKey("constituencies.id"), nullable=True, index=True)
    promise_text = db.Column(db.Text, nullable=False)
    normalized_promise = db.Column(db.Text, nullable=False)
    promise_category = db.Column(db.String(80), nullable=False, index=True)
    promise_type = db.Column(db.String(40), nullable=False, default="candidate")  # candidate, party_manifesto
    commitment_strength = db.Column(db.String(40), nullable=False, default="explicit")  # explicit, conditional, aspirational
    statement_classification = db.Column(db.String(40), nullable=False, default="actual_promise")
    numerical_commitment = db.Column(db.String(120), nullable=True)
    promise_date = db.Column(db.String(40), nullable=True)
    geographic_scope = db.Column(db.String(120), nullable=True)
    source_id = db.Column(db.Integer, nullable=True)
    verification_status = db.Column(
        db.String(40), nullable=False, default="secondary_public"
    )  # verified_official, secondary_public, awaiting_verification, rejected
    fulfillment_status = db.Column(
        db.String(40), nullable=False, default="not_yet_evaluated"
    )  # not_yet_evaluated, in_progress, partially_fulfilled, fulfilled, not_fulfilled, unable_to_verify
    authority_responsible = db.Column(db.String(160), nullable=True)
    expected_timeframe = db.Column(db.String(80), nullable=True)
    outcome_evidence = db.Column(db.Text, nullable=True)
    content_hash = db.Column(db.String(64), nullable=False, index=True)
    is_duplicate_speech = db.Column(db.Boolean, nullable=False, default=False)
    status_updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    sources = db.relationship(
        "PromiseSource", back_populates="promise", cascade="all, delete-orphan"
    )
    theme_matches = db.relationship(
        "PromiseThemeMatch", back_populates="promise", cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "politician_id": self.politician_id,
            "party_id": self.party_id,
            "election_id": self.election_id,
            "constituency_id": self.constituency_id,
            "promise_text": self.promise_text,
            "normalized_promise": self.normalized_promise,
            "promise_category": self.promise_category,
            "promise_type": self.promise_type,
            "commitment_strength": self.commitment_strength,
            "statement_classification": self.statement_classification,
            "numerical_commitment": self.numerical_commitment,
            "promise_date": self.promise_date,
            "geographic_scope": self.geographic_scope,
            "verification_status": self.verification_status,
            "fulfillment_status": self.fulfillment_status,
            "authority_responsible": self.authority_responsible,
            "expected_timeframe": self.expected_timeframe,
            "outcome_evidence": self.outcome_evidence,
            "is_duplicate_speech": self.is_duplicate_speech,
            "status_updated_at": self.status_updated_at.isoformat() if self.status_updated_at else None,
            "sources": [s.to_dict() for s in self.sources],
            "themes": [
                {
                    "theme_id": tm.theme_id,
                    "theme_name": tm.theme.theme_name if tm.theme else None,
                    "similarity_score": tm.similarity_score,
                }
                for tm in self.theme_matches
            ],
        }


class PromiseSource(db.Model):
    __tablename__ = "promise_sources"

    id = db.Column(db.Integer, primary_key=True)
    promise_id = db.Column(db.Integer, db.ForeignKey("political_promises.id"), nullable=False, index=True)
    source_name = db.Column(db.String(200), nullable=False)
    source_url = db.Column(db.String(600), nullable=False)
    source_type = db.Column(db.String(40), nullable=False, default="news_article")  # news_article, video_transcript, manifesto, speech, press_conference, social_post
    source_title = db.Column(db.String(300), nullable=True)
    publication_date = db.Column(db.String(60), nullable=True)
    speaker_name = db.Column(db.String(180), nullable=True)
    transcript_excerpt = db.Column(db.Text, nullable=True)
    timestamp_in_video = db.Column(db.String(40), nullable=True)
    page_number = db.Column(db.String(30), nullable=True)
    source_language = db.Column(db.String(20), nullable=False, default="en")
    source_reliability = db.Column(db.Float, nullable=False, default=0.8)
    evidence_confidence = db.Column(db.Float, nullable=False, default=0.85)
    url_hash = db.Column(db.String(64), nullable=True, index=True)

    promise = db.relationship("PoliticalPromise", back_populates="sources")

    def to_dict(self):
        return {
            "id": self.id,
            "promise_id": self.promise_id,
            "source_name": self.source_name,
            "source_url": self.source_url,
            "source_type": self.source_type,
            "source_title": self.source_title,
            "publication_date": self.publication_date,
            "speaker_name": self.speaker_name,
            "transcript_excerpt": self.transcript_excerpt,
            "timestamp_in_video": self.timestamp_in_video,
            "page_number": self.page_number,
            "source_language": self.source_language,
            "source_reliability": self.source_reliability,
            "evidence_confidence": self.evidence_confidence,
        }


class PromiseTheme(db.Model):
    __tablename__ = "promise_themes"

    id = db.Column(db.Integer, primary_key=True)
    theme_name = db.Column(db.String(180), nullable=False, unique=True)
    category = db.Column(db.String(80), nullable=False, index=True)
    normalized_description = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "theme_name": self.theme_name,
            "category": self.category,
            "normalized_description": self.normalized_description,
        }


class PromiseThemeMatch(db.Model):
    __tablename__ = "promise_theme_matches"

    id = db.Column(db.Integer, primary_key=True)
    promise_id = db.Column(db.Integer, db.ForeignKey("political_promises.id"), nullable=False, index=True)
    theme_id = db.Column(db.Integer, db.ForeignKey("promise_themes.id"), nullable=False, index=True)
    similarity_score = db.Column(db.Float, nullable=False, default=0.85)

    promise = db.relationship("PoliticalPromise", back_populates="theme_matches")
    theme = db.relationship("PromiseTheme")


class PromiseAggregation(db.Model):
    __tablename__ = "promise_aggregations"

    id = db.Column(db.Integer, primary_key=True)
    politician_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    theme_id = db.Column(db.Integer, db.ForeignKey("promise_themes.id"), nullable=False, index=True)
    verified_mention_count = db.Column(db.Integer, nullable=False, default=0)
    independent_source_count = db.Column(db.Integer, nullable=False, default=0)
    distinct_date_count = db.Column(db.Integer, nullable=False, default=0)
    first_mentioned_at = db.Column(db.String(60), nullable=True)
    last_mentioned_at = db.Column(db.String(60), nullable=True)
    reporting_period = db.Column(db.String(80), nullable=True)
    rank_score = db.Column(db.Float, nullable=False, default=0.0)
    rank_breakdown = db.Column(db.JSON, nullable=True)

    theme = db.relationship("PromiseTheme")

    def to_dict(self):
        return {
            "id": self.id,
            "politician_id": self.politician_id,
            "theme_id": self.theme_id,
            "theme_name": self.theme.theme_name if self.theme else None,
            "category": self.theme.category if self.theme else None,
            "verified_mention_count": self.verified_mention_count,
            "independent_source_count": self.independent_source_count,
            "distinct_date_count": self.distinct_date_count,
            "first_mentioned_at": self.first_mentioned_at,
            "last_mentioned_at": self.last_mentioned_at,
            "reporting_period": self.reporting_period,
            "rank_score": self.rank_score,
            "rank_breakdown": self.rank_breakdown,
        }


class PromiseResearchJob(db.Model):
    __tablename__ = "promise_research_jobs"

    id = db.Column(db.Integer, primary_key=True)
    job_scope = db.Column(db.String(40), nullable=False)  # politician, constituency, election, source_url
    target_id = db.Column(db.Integer, nullable=True)
    target_label = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(40), nullable=False, default="queued")
    sources_discovered = db.Column(db.Integer, nullable=False, default=0)
    videos_processed = db.Column(db.Integer, nullable=False, default=0)
    promises_extracted = db.Column(db.Integer, nullable=False, default=0)
    duplicates_skipped = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text, nullable=True)
    started_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "job_scope": self.job_scope,
            "target_id": self.target_id,
            "target_label": self.target_label,
            "status": self.status,
            "sources_discovered": self.sources_discovered,
            "videos_processed": self.videos_processed,
            "promises_extracted": self.promises_extracted,
            "duplicates_skipped": self.duplicates_skipped,
            "error_message": self.error_message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class StateUT(db.Model):
    __tablename__ = "states"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True, index=True)
    state_type = db.Column(db.String(20), nullable=False)  # State, Union Territory
    iso_code = db.Column(db.String(10), nullable=True)

    def to_dict(self):
        return {"id": self.id, "name": self.name, "state_type": self.state_type, "iso_code": self.iso_code}


class PoliticianAlias(db.Model):
    __tablename__ = "politician_aliases"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    alias_name = db.Column(db.String(180), nullable=False, index=True)
    language = db.Column(db.String(20), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class ParliamentMember(db.Model):
    __tablename__ = "parliament_members"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    house = db.Column(db.String(40), nullable=False, index=True)  # Lok Sabha, Rajya Sabha
    term_number = db.Column(db.String(40), nullable=True)
    constituency_or_state = db.Column(db.String(160), nullable=True)
    party_name = db.Column(db.String(160), nullable=True)
    is_nominated = db.Column(db.Boolean, nullable=False, default=False)
    is_current = db.Column(db.Boolean, nullable=False, default=False, index=True)
    start_year = db.Column(db.Integer, nullable=True)
    end_year = db.Column(db.Integer, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class StateAssemblyMember(db.Model):
    __tablename__ = "state_assembly_members"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    house = db.Column(db.String(40), nullable=False, default="Vidhan Sabha")  # Vidhan Sabha, Vidhan Parishad
    state = db.Column(db.String(100), nullable=False, index=True)
    constituency_name = db.Column(db.String(160), nullable=True)
    party_name = db.Column(db.String(160), nullable=True)
    is_current = db.Column(db.Boolean, nullable=False, default=False, index=True)
    term_year = db.Column(db.Integer, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class Minister(db.Model):
    __tablename__ = "ministers"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    office_title = db.Column(db.String(200), nullable=False)  # Prime Minister, Chief Minister, Union Minister, State Minister, Governor
    jurisdiction = db.Column(db.String(100), nullable=False, index=True)  # Union of India / State
    is_current = db.Column(db.Boolean, nullable=False, default=False, index=True)
    start_date = db.Column(db.String(40), nullable=True)
    end_date = db.Column(db.String(40), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class PoliticalOffice(db.Model):
    __tablename__ = "political_offices"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=False, index=True)
    office_name = db.Column(db.String(200), nullable=False)
    role_category = db.Column(db.String(60), nullable=False, default="elected_representative")
    tenure = db.Column(db.String(100), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)


class GeographicCoverage(db.Model):
    __tablename__ = "geographic_coverage"

    id = db.Column(db.Integer, primary_key=True)
    state_name = db.Column(db.String(100), nullable=False, unique=True, index=True)
    region_type = db.Column(db.String(30), nullable=False)  # State, Union Territory
    parliamentary_constituencies_count = db.Column(db.Integer, nullable=False, default=0)
    assembly_elections_count = db.Column(db.Integer, nullable=False, default=0)
    total_candidates = db.Column(db.Integer, nullable=False, default=0)
    elected_representatives = db.Column(db.Integer, nullable=False, default=0)
    historical_elections_count = db.Column(db.Integer, nullable=False, default=0)
    affidavits_count = db.Column(db.Integer, nullable=False, default=0)
    coverage_status = db.Column(db.String(40), nullable=False, default="partial")  # complete, partial, missing
    missing_datasets = db.Column(db.Text, nullable=True)
    last_synced_at = db.Column(db.DateTime(timezone=True), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "state_name": self.state_name,
            "region_type": self.region_type,
            "parliamentary_constituencies_count": self.parliamentary_constituencies_count,
            "assembly_elections_count": self.assembly_elections_count,
            "total_candidates": self.total_candidates,
            "elected_representatives": self.elected_representatives,
            "historical_elections_count": self.historical_elections_count,
            "affidavits_count": self.affidavits_count,
            "coverage_status": self.coverage_status,
            "missing_datasets": self.missing_datasets,
            "last_synced_at": self.last_synced_at.isoformat() if self.last_synced_at else None,
        }


class DataConflictReview(db.Model):
    """Stores low-confidence candidate identity matches or cross-source disagreements for human review."""
    __tablename__ = "data_conflict_reviews"

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True, index=True)
    other_candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True)
    conflict_type = db.Column(db.String(60), nullable=False)  # identity_ambiguity, source_disagreement
    field_name = db.Column(db.String(100), nullable=True)
    source_a_value = db.Column(db.Text, nullable=True)
    source_b_value = db.Column(db.Text, nullable=True)
    confidence_score = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(30), nullable=False, default="open")  # open, resolved, dismissed
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "candidate_id": self.candidate_id,
            "other_candidate_id": self.other_candidate_id,
            "conflict_type": self.conflict_type,
            "field_name": self.field_name,
            "source_a_value": self.source_a_value,
            "source_b_value": self.source_b_value,
            "confidence_score": self.confidence_score,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ChatSession(db.Model):
    """Stores Netra AI conversation context (messages persisted only when user grants consent)."""
    __tablename__ = "chat_sessions"

    id = db.Column(db.Integer, primary_key=True)
    session_token = db.Column(db.String(64), nullable=False, unique=True, index=True)
    primary_candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id"), nullable=True, index=True)
    compare_candidate_ids = db.Column(db.JSON, nullable=False, default=list)
    constituency_id = db.Column(db.Integer, db.ForeignKey("constituencies.id"), nullable=True)
    language = db.Column(db.String(10), nullable=False, default="en")
    consent_to_store = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    messages = db.relationship(
        "ChatMessage",
        backref="session",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at.asc(), ChatMessage.id.asc()",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "session_token": self.session_token,
            "primary_candidate_id": self.primary_candidate_id,
            "compare_candidate_ids": self.compare_candidate_ids or [],
            "constituency_id": self.constituency_id,
            "language": self.language,
            "consent_to_store": self.consent_to_store,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)  # user, assistant
    content = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(10), nullable=False, default="en")
    intent = db.Column(db.String(50), nullable=True)
    citations = db.Column(db.JSON, nullable=False, default=list)
    research_breakdown = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "language": self.language,
            "intent": self.intent,
            "citations": self.citations or [],
            "research_breakdown": self.research_breakdown,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
