"""Project-wide constants shared across pipeline stages."""

# Prompt set version recorded in PaperManifest / analysis.json for traceability.
PROMPT_VERSION = "paper_analysis_v1"

# Workspace layout (relative to WORKSPACE_DIR).
PAPERS_DIRNAME = "papers"
JOBS_DIRNAME = "jobs"
TMP_DIRNAME = "tmp"
LIBRARY_CSV_FILENAME = "library.csv"

# Per-paper artifacts (relative to papers/<paper_id>/).
ORIGINAL_PDF_FILENAME = "original.pdf"
MANIFEST_FILENAME = "manifest.json"
PARSED_DIRNAME = "parsed"
PARSED_RAW_DIRNAME = "raw"  # MinerU's own output tree, kept for traceability (R2)
PARSED_MD_FILENAME = "document.md"
ASSETS_DIRNAME = "assets"
NORMALIZED_DIRNAME = "normalized"
NORMALIZED_MD_FILENAME = "document.md"
CHUNKS_FILENAME = "chunks.json"
ANALYSIS_JSON_FILENAME = "analysis.json"
ANALYSIS_DIRNAME = "analysis"
ANALYSIS_STAGES_DIRNAME = "stages"
ANALYSIS_MD_FILENAME = "analysis.md"
ANALYSIS_HISTORY_DIRNAME = "analysis/history"

# paper_id format: "paper_" + first 12 hex chars of a uuid4.
PAPER_ID_PREFIX = "paper_"
PAPER_ID_HEX_LENGTH = 12
PAPER_ID_PATTERN = rf"^{PAPER_ID_PREFIX}[a-f0-9]{{{PAPER_ID_HEX_LENGTH}}}$"

# job_id format: "job_" + first 12 hex chars of a uuid4.
JOB_ID_PREFIX = "job_"
JOB_ID_HEX_LENGTH = 12
JOB_ID_PATTERN = rf"^{JOB_ID_PREFIX}[a-f0-9]{{{JOB_ID_HEX_LENGTH}}}$"

# App identity used for outbound HTTP requests.
APP_VERSION = "0.1.0"
USER_AGENT = f"PaperLens/{APP_VERSION} (+https://github.com/paperlens/paperlens)"

# Download safety.
MAX_REDIRECTS = 5

# PDF validation.
PDF_MAGIC_HEADER = b"%PDF-"

# Taxonomy config (relative to repo root).
TAXONOMY_FILENAME = "config/taxonomy.yaml"

# Tag normalization limits (see architecture doc M12).
MAX_TAGS_PER_DIMENSION = 8

# Below this many non-whitespace characters a parsed document is likely a
# scanned PDF with poor text extraction (architecture doc R5).
MIN_MEANINGFUL_CHARS = 500

# Heading used for the synthetic section holding pre-heading content.
FRONT_MATTER_HEADING = "(front matter)"
