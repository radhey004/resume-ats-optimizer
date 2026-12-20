"""Canonical skill taxonomy, alias normalization, and deterministic text tokenization."""

from __future__ import annotations

import re
from typing import Dict, List, Set

# Map canonical skill name -> set of aliases / surface forms (all lowercase).
SKILL_TAXONOMY: Dict[str, Set[str]] = {
    # Programming Languages
    "Python": {"python", "python3", "py"},
    "Java": {"java"},
    "C++": {"c++", "cpp"},
    "C": {"c language"},
    "JavaScript": {"javascript", "js", "ecmascript"},
    "TypeScript": {"typescript", "ts"},
    "Go": {"golang", "go lang"},
    "Rust": {"rust", "rustlang"},
    "SQL": {"sql", "structured query language"},
    "R": {"r programming", "r language"},
    "Bash": {"bash", "shell scripting", "shell"},
    # ML / AI / Data Science
    "PyTorch": {"pytorch", "torch"},
    "TensorFlow": {"tensorflow", "tf"},
    "Keras": {"keras"},
    "Scikit-Learn": {"scikit-learn", "sklearn", "scikit learn"},
    "Pandas": {"pandas"},
    "NumPy": {"numpy"},
    "SciPy": {"scipy"},
    "Matplotlib": {"matplotlib"},
    "Seaborn": {"seaborn"},
    "OpenCV": {"opencv", "cv2"},
    "Hugging Face": {"hugging face", "huggingface", "transformers"},
    "LangChain": {"langchain"},
    "LlamaIndex": {"llamaindex"},
    "NLP": {"nlp", "natural language processing"},
    "Computer Vision": {"computer vision", "cv"},
    "Deep Learning": {"deep learning", "neural networks"},
    "Machine Learning": {"machine learning", "ml"},
    "LLMs": {"llm", "llms", "large language models", "large language model"},
    "RAG": {"rag", "retrieval augmented generation", "retrieval-augmented generation"},
    "XGBoost": {"xgboost"},
    "LightGBM": {"lightgbm"},
    "MLflow": {"mlflow"},
    "Weights & Biases": {"weights & biases", "wandb", "weights and biases"},
    "Jupyter": {"jupyter", "jupyter notebook", "jupyter notebooks"},
    # Backend & Web Frameworks
    "FastAPI": {"fastapi", "fast api"},
    "Flask": {"flask"},
    "Django": {"django"},
    "Node.js": {"node.js", "nodejs", "node js"},
    "Express.js": {"express.js", "expressjs", "express"},
    "React": {"react", "reactjs", "react.js"},
    "Next.js": {"next.js", "nextjs"},
    "REST APIs": {"rest", "rest api", "rest apis", "restful", "restful apis"},
    "GraphQL": {"graphql"},
    "Streamlit": {"streamlit"},
    "HTML/CSS": {"html", "css", "html/css", "html5", "css3"},
    # Databases & Data Engineering
    "PostgreSQL": {"postgresql", "postgres"},
    "MySQL": {"mysql"},
    "SQLite": {"sqlite"},
    "MongoDB": {"mongodb", "mongo"},
    "Redis": {"redis"},
    "Elasticsearch": {"elasticsearch", "elastic search"},
    "Apache Spark": {"spark", "apache spark", "pyspark"},
    "Apache Kafka": {"kafka", "apache kafka"},
    "Airflow": {"airflow", "apache airflow"},
    "Vector Databases": {"vector database", "vector databases", "pinecone", "faiss", "chroma", "chromadb", "weaviate", "qdrant"},
    # Cloud & DevOps
    "Docker": {"docker", "containers", "containerization"},
    "Kubernetes": {"kubernetes", "k8s"},
    "AWS": {"aws", "amazon web services"},
    "GCP": {"gcp", "google cloud", "google cloud platform"},
    "Azure": {"azure", "microsoft azure"},
    "Linux": {"linux", "unix"},
    "Git": {"git", "github", "gitlab", "version control"},
    "CI/CD": {"ci/cd", "cicd", "github actions", "jenkins"},
    "Terraform": {"terraform"},
    # Testing & Engineering Practices
    "Pytest": {"pytest", "unit testing", "unit tests"},
    "Data Structures & Algorithms": {"data structures", "algorithms", "dsa"},
    "System Design": {"system design"},
    "Prompt Engineering": {"prompt engineering"},
    "Fine-Tuning": {"fine-tuning", "fine tuning", "lora", "qlora", "peft"},
    "Evaluation & Benchmarking": {"model evaluation", "evaluation", "benchmarking", "a/b testing"},
}

# Build reverse lookup: alias -> canonical skill name
ALIAS_TO_CANONICAL: Dict[str, str] = {}
for canonical, aliases in SKILL_TAXONOMY.items():
    ALIAS_TO_CANONICAL[canonical.lower()] = canonical
    for alias in aliases:
        ALIAS_TO_CANONICAL[alias.lower()] = canonical

# Pre-compile regex patterns sorted longest-first to avoid partial shadowing
_SORTED_ALIASES: List[str] = sorted(ALIAS_TO_CANONICAL.keys(), key=len, reverse=True)
_ALIAS_PATTERNS: List[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"(?<![a-z0-9_+#]){re.escape(alias)}(?![a-z0-9_+#])", re.IGNORECASE), ALIAS_TO_CANONICAL[alias])
    for alias in _SORTED_ALIASES
]

STOPWORDS: Set[str] = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "up", "about", "into", "over", "after", "is", "are", "was", "were",
    "be", "been", "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "shall", "should", "can", "could", "may", "might", "must", "that", "this", "these",
    "those", "it", "its", "they", "them", "their", "we", "our", "you", "your", "as",
    "if", "then", "than", "so", "such", "not", "no", "nor", "only", "own", "same",
    "too", "very", "just", "using", "used", "use", "work", "working", "experience",
    "strong", "good", "ability", "skills", "knowledge", "understanding", "familiarity",
    "proficiency", "proficient", "years", "year", "plus", "preferred", "required",
    "responsibilities", "requirements", "qualifications", "role", "intern", "internship",
    "team", "teams", "projects", "project", "etc", "including", "across", "through",
    "within", "well", "new", "other", "also", "more", "most", "all", "any", "both",
}

EDUCATION_KEYWORDS: Dict[str, Set[str]] = {
    "Computer Science": {"computer science", "cs", "cse", "computer engineering"},
    "Data Science": {"data science", "data analytics"},
    "Artificial Intelligence": {"artificial intelligence", "ai", "machine learning"},
    "Software Engineering": {"software engineering", "information technology", "it"},
    "Mathematics / Statistics": {"mathematics", "math", "statistics", "applied math"},
    "Bachelor's Degree": {"b.tech", "btech", "b.e.", "b.s.", "bs", "bsc", "b.sc", "bachelor", "undergraduate"},
    "Master's Degree": {"m.tech", "mtech", "m.s.", "ms", "msc", "m.sc", "master", "graduate"},
}


def normalize_skill(raw_skill: str) -> str:
    """Normalize a single skill string to its canonical name if known."""
    cleaned = raw_skill.strip()
    if not cleaned:
        return ""
    lower = cleaned.lower()
    if lower in ALIAS_TO_CANONICAL:
        return ALIAS_TO_CANONICAL[lower]
    return cleaned


def extract_canonical_skills(text: str) -> Set[str]:
    """Extract the unique set of canonical skills mentioned in free text."""
    if not text:
        return set()
    found: Set[str] = set()
    for pattern, canonical in _ALIAS_PATTERNS:
        if pattern.search(text):
            found.add(canonical)
    return found


def extract_education_keywords(text: str) -> Set[str]:
    """Extract canonical education/degree keywords from text."""
    if not text:
        return set()
    lower = text.lower()
    found: Set[str] = set()
    for canonical, aliases in EDUCATION_KEYWORDS.items():
        for alias in aliases:
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", lower):
                found.add(canonical)
                break
    return found


def tokenize_content(text: str) -> Set[str]:
    """Return a deterministic set of normalized content tokens (binary presence)."""
    if not text:
        return set()
    # Keep alphanumeric tokens plus c++ / node.js style symbols
    raw_tokens = re.findall(r"[a-z0-9][a-z0-9+#.-]*", text.lower())
    tokens: Set[str] = set()
    for tok in raw_tokens:
        tok = tok.strip(".-")
        if len(tok) < 2 or tok in STOPWORDS:
            continue
        # Light deterministic stemming for common plural/verb suffixes
        if len(tok) > 4 and tok.endswith("ing"):
            tok = tok[:-3]
        elif len(tok) > 4 and tok.endswith("ed"):
            tok = tok[:-2]
        elif len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        if tok not in STOPWORDS:
            tokens.add(tok)
    return tokens
