"""Extract explicit JD requirements, preserving their source text."""

from dataclasses import dataclass
import re

from utils.text_processing import contains, normalize, passages

SKILLS = {
    "Python": (), "Java": (), "JavaScript": ("js",), "TypeScript": ("ts",), "SQL": (),
    "C++": ("cpp",), "C#": ("c sharp",), "Go": ("golang",), "Rust": (), "Ruby": (),
    "PHP": (), "Swift": (), "Kotlin": (), "Scala": (), "R programming": ("r language",),
    "Machine learning": ("ml",), "Deep learning": (), "Data analysis": ("data analytics",),
    "Data engineering": (), "Data modeling": ("data modelling",), "Statistics": ("statistical analysis",),
    "Natural language processing": ("nlp",), "Computer vision": (), "ETL": ("extract transform load",),
    "REST APIs": ("rest api", "restful api", "restful apis"), "GraphQL": (),
    "CI/CD": ("continuous integration and delivery", "continuous integration and deployment"),
    "Software testing": ("automated testing", "test automation"), "Unit testing": ("unit tests",),
    "Agile": (), "Scrum": (), "Cybersecurity": ("cyber security",), "Network administration": (),
    "Accounting": (), "Financial modeling": ("financial modelling",), "Bookkeeping": (),
    "Project management": (), "Customer service": ("customer support",), "Copywriting": (),
    "SEO": ("search engine optimization",), "UX research": ("user research",),
}
TOOLS = {
    "AWS": ("amazon web services",), "Azure": ("microsoft azure",),
    "Google Cloud": ("gcp", "google cloud platform"), "Docker": (), "Kubernetes": ("k8s",),
    "Terraform": (), "Ansible": (), "Jenkins": (), "Git": (), "GitHub": (), "GitHub Actions": (),
    "GitLab": (), "Linux": (), "PostgreSQL": ("postgres",), "MySQL": (), "MongoDB": (),
    "Redis": (), "SQLite": (), "SQL Server": ("mssql",), "Oracle Database": ("oracle db",),
    "React": ("react.js", "reactjs"), "Vue": ("vue.js", "vuejs"), "Angular": (),
    "Node.js": ("nodejs",), "Django": (), "Flask": (), "FastAPI": (), "Spring Boot": (),
    "Pandas": (), "NumPy": (), "scikit-learn": ("sklearn",), "PyTorch": (), "TensorFlow": (),
    "Spark": ("apache spark", "pyspark"), "Kafka": ("apache kafka",), "Airflow": ("apache airflow",),
    "Snowflake": (), "Databricks": (), "BigQuery": (), "Tableau": (), "Power BI": (),
    "Excel": ("microsoft excel",), "Salesforce": (), "Jira": (), "Figma": (), "AutoCAD": (),
    "Adobe Photoshop": ("photoshop",), "QuickBooks": (), "Zendesk": (), "Selenium": (),
}
DEGREES = {
    "High school diploma": ("high school", "ged"),
    "Associate degree": ("associate's", "associate degree", "associates degree"),
    "Bachelor's degree": ("bachelor's", "bachelors", "bachelor", "b.s.", "b.a.", "bsc"),
    "Master's degree": ("master's", "masters", "master degree", "m.s.", "m.a.", "msc", "mba"),
    "Doctorate": ("doctorate", "doctoral degree", "phd", "ph.d."),
}
YEARS = re.compile(
    r"(?<![\w.])(\d{1,2}(?:\.\d+)?)(?:\s*(?:[-–—]|to)\s*\d{1,2}(?:\.\d+)?)?"
    r"\s*\+?\s*years?\b"
)
HEADINGS = {
    "Technical Skills": ("skills", "technical skills", "core skills"),
    "Tools & Technologies": ("tools", "tools & technologies", "tools and technologies", "tech stack"),
    "Qualifications": ("qualifications", "requirements", "required qualifications", "minimum qualifications",
                       "preferred skills", "nice to have", "what we are looking for", "required skills",
                       "preferred qualifications", "what you bring", "what you'll need"),
    "Education": ("education", "educational requirements"),
    "Experience": ("experience", "work experience"),
    "Responsibilities": ("responsibilities", "key responsibilities", "duties", "what you'll do",
                         "job responsibilities", "what you will do"),
}
ACTION = re.compile(
    r"^(?:design|build|develop|manage|lead|maintain|analy[sz]e|implement|collaborate|deliver|"
    r"support|create|deploy|monitor|write|conduct|prepare|oversee|coordinate|troubleshoot|own|"
    r"optimize|operate|review|evaluate|drive|ensure|partner|improve)\b"
)
QUALIFIER = re.compile(
    r"\b(certification|certified|licen[sc]e[ds]?|proficiency|proficient|ability|knowledge|"
    r"familiarity|expertise|fluen\w*|clearance|credential|required|must have)\b"
)
NON_REQUIREMENT_HEADINGS = {
    "about us", "about the company", "about the role", "company overview",
    "benefits", "compensation", "what we offer", "how to apply", "equal opportunity",
}


@dataclass(frozen=True)
class Requirement:
    category: str
    label: str
    source: str
    kind: str = "statement"
    aliases: tuple[str, ...] = ()
    preferred: bool = False


def mentions(text: str, catalog: dict[str, tuple[str, ...]]) -> list[str]:
    return [
        label for label, aliases in catalog.items()
        if any(contains(text, normalize(term)) for term in (label, *aliases))
    ]


def analyze_jd(text: str) -> list[Requirement]:
    requirements = {}
    section = ""
    section_preferred = False

    for passage in passages(text):
        line = passage
        raw = normalize(line)
        head, separator, body = raw.partition(":")
        heading = next((category for category, names in HEADINGS.items() if head in names), "")
        if heading:
            section = heading
            section_preferred = "preferred" in head or head == "nice to have"
            if not separator or not body:
                continue
            line = line.split(":", 1)[1].strip()
            raw = normalize(line)
        elif head in NON_REQUIREMENT_HEADINGS:
            section = "Overview"
            section_preferred = False
            continue
        elif raw.endswith(":"):
            section = ""
            section_preferred = False
            continue
        elif section == "Overview":
            continue
        if re.search(r"\b(?:not required|no experience (?:is )?required)\b", raw):
            continue
        preferred = section_preferred or bool(re.search(r"\b(preferred|nice to have|desirable|a plus|bonus)\b", raw))

        def add(category, label, kind="statement", aliases=()):
            key = (category, normalize(label))
            if key not in requirements or (requirements[key].preferred and not preferred):
                requirements[key] = Requirement(category, label, line, kind, aliases, preferred)

        skills = mentions(raw, SKILLS)
        tools = mentions(raw, TOOLS)
        for label in skills:
            add("Technical Skills", label, "entity", SKILLS[label])
        for label in tools:
            add("Tools & Technologies", label, "entity", TOOLS[label])

        if mentions(raw, DEGREES) or section == "Education" or re.search(r"\bdegree\b", raw):
            add("Education", line, "education")
        if YEARS.search(raw) or section == "Experience" or re.search(r"\bexperience (?:in|with|working|using|as|leading)\b", raw):
            add("Experience", line, "experience")
        if section == "Responsibilities" or ACTION.match(raw):
            add("Responsibilities", line)
        elif section in {"Technical Skills", "Tools & Technologies"} or (
            section == "Qualifications" and (skills or tools) and not QUALIFIER.search(raw)
            and not YEARS.search(raw) and not mentions(raw, DEGREES)
        ):
            for item in re.split(r"[,|]|\s+and\s+", line):
                item = item.strip()
                if item and not mentions(normalize(item), SKILLS | TOOLS):
                    category = "Technical Skills" if section == "Qualifications" else section
                    add(category, item, "entity")
        elif (QUALIFIER.search(raw) and not mentions(raw, DEGREES)
              and (not (skills or tools) or re.search(r"\b(certif\w*|licen[sc]\w*|clearance)\b", raw))):
            add("Qualifications", line)
        elif not (skills or tools) and not YEARS.search(raw) and section != "Education":
            if section == "Qualifications" or not requirements:
                add("Qualifications", line)
    return list(requirements.values())


KEYWORD_IGNORE = {
    "job", "role", "work", "team", "years", "year", "experience", "required", "requirements",
    "responsibilities", "qualifications", "preferred", "skills", "strong", "excellent", "working",
    "ability", "knowledge", "including", "minimum", "using", "looking", "candidate", "seeking",
    "education", "degree", "proficiency", "familiarity", "tools", "technologies",
}
