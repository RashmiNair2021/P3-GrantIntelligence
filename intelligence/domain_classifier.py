"""Domain taxonomy with conceptual expansion.

Lets a "poultry disease detection" idea match calls labelled Agritech,
Veterinary Technology, Animal Healthcare, Precision Agriculture, etc.
"""
from __future__ import annotations

import re

# domain -> (keywords/synonyms, related domains)
TAXONOMY: dict[str, tuple[list[str], list[str]]] = {
    "Artificial Intelligence": (["artificial intelligence", "ai", "machine learning", "ml", "deep learning",
                                 "neural network", "nlp", "natural language", "llm", "generative ai",
                                 "predictive analytics", "data science"], ["Computer Vision", "Data Analytics"]),
    "Computer Vision": (["computer vision", "image processing", "image analysis", "object detection",
                         "video analytics", "camera", "cctv", "image recognition", "crowd counting",
                         "visual inspection", "drone imagery", "segmentation"], ["Artificial Intelligence"]),
    "Agriculture": (["agriculture", "agri", "farm", "farmer", "crop", "soil", "irrigation", "harvest",
                     "agritech", "agrotech", "horticulture", "fisheries", "aquaculture"],
                    ["Agritech", "Precision Agriculture", "Rural Innovation", "Digital Agriculture"]),
    "Agritech": (["agritech", "agri-tech", "agricultural technology", "farm technology"],
                 ["Agriculture", "Precision Agriculture", "Digital Agriculture"]),
    "Precision Agriculture": (["precision agriculture", "precision farming", "smart farming",
                               "precision livestock", "crop monitoring", "yield prediction", "drone spraying"],
                              ["Agriculture", "Agritech", "Drones"]),
    "Digital Agriculture": (["digital agriculture", "farm data", "agri platform", "e-agriculture"],
                            ["Agriculture", "Agritech"]),
    "Animal Healthcare": (["animal health", "livestock", "poultry", "cattle", "dairy", "veterinary", "vet",
                           "animal disease", "avian", "broiler", "piggery", "goat", "sheep"],
                          ["Veterinary Technology", "Agriculture", "Agritech", "Precision Agriculture"]),
    "Veterinary Technology": (["veterinary", "vet tech", "animal diagnostics", "livestock health"],
                              ["Animal Healthcare"]),
    "Rural Innovation": (["rural", "village", "grassroots", "panchayat", "tribal", "smallholder"],
                         ["Agriculture", "Social Innovation"]),
    "Healthcare": (["healthcare", "health", "medical", "diagnostic", "hospital", "patient", "clinical",
                    "medtech", "medical device", "telemedicine", "disease detection"],
                   ["Biotechnology", "Medical Devices"]),
    "Medical Devices": (["medical device", "medtech", "point of care", "wearable health", "implant"],
                        ["Healthcare"]),
    "Biotechnology": (["biotechnology", "biotech", "genomics", "bioinformatics", "vaccine", "biologics",
                       "molecular", "synthetic biology", "enzyme", "microbial", "biosensor", "biopharma",
                       "diagnostics kit", "cell therapy"], ["Healthcare", "Life Sciences"]),
    "Life Sciences": (["life sciences", "biology", "pharmaceutical", "drug discovery"], ["Biotechnology"]),
    "Women's Health & Hygiene": (["sanitary pad", "menstrual", "feminine hygiene", "women health",
                                  "menstruation"], ["Healthcare", "Social Innovation", "Public Health"]),
    "Public Health": (["public health", "sanitation", "hygiene", "epidemiology", "community health"],
                      ["Healthcare"]),
    "Waste Management": (["waste", "solid waste", "segregation", "recycling", "garbage", "landfill",
                          "circular economy", "e-waste", "plastic waste"],
                         ["Environment", "Clean Technology", "Smart Cities"]),
    "Environment": (["environment", "pollution", "climate", "air quality", "water quality",
                     "sustainability", "carbon"], ["Clean Technology"]),
    "Clean Technology": (["cleantech", "clean technology", "green technology", "climate tech"],
                         ["Environment", "Renewable Energy"]),
    "Renewable Energy": (["renewable", "solar", "wind energy", "battery", "energy storage", "bms",
                          "battery management", "ev", "electric vehicle", "hydrogen", "green energy",
                          "fuel cell", "power electronics", "smart grid"],
                         ["Clean Technology", "Energy Storage"]),
    "Energy Storage": (["battery", "energy storage", "lithium", "supercapacitor", "battery management"],
                       ["Renewable Energy"]),
    "Robotics": (["robot", "robotics", "cobot", "manipulator", "autonomous robot", "industrial automation",
                  "automation", "plc", "mechatronics"], ["Manufacturing", "Industry 4.0"]),
    "Manufacturing": (["manufacturing", "factory", "production line", "industrial"], ["Industry 4.0"]),
    "Industry 4.0": (["industry 4.0", "iiot", "smart manufacturing", "digital twin", "predictive maintenance"],
                     ["Manufacturing", "Internet of Things"]),
    "Drones": (["drone", "uav", "unmanned aerial", "quadcopter"], ["Aerospace", "Precision Agriculture"]),
    "Aerospace": (["aerospace", "aviation", "space", "satellite"], ["Drones"]),
    "Internet of Things": (["iot", "internet of things", "sensor", "embedded", "smart device", "edge device",
                            "vending machine", "dispensing machine"], ["Electronics", "Smart Cities"]),
    "Electronics": (["electronics", "semiconductor", "pcb", "hardware", "embedded system", "vlsi"],
                    ["Internet of Things"]),
    "Fintech": (["fintech", "upi", "payment", "digital payment", "banking", "lending", "insurance"],
                ["Digital Public Infrastructure"]),
    "Digital Public Infrastructure": (["upi", "aadhaar", "digilocker", "ondc", "public digital"], ["Fintech"]),
    "Public Safety": (["public safety", "crowd", "surveillance", "disaster", "security", "policing",
                       "emergency response", "stampede"], ["Smart Cities", "Computer Vision"]),
    "Smart Cities": (["smart city", "urban", "traffic", "municipal", "mobility"], ["Internet of Things"]),
    "Defence": (["defence", "defense", "military", "armed forces"], ["Aerospace"]),
    "Education": (["education", "edtech", "learning platform", "school", "skilling"], []),
    "Social Innovation": (["social impact", "affordable", "underserved", "inclusion", "women empowerment",
                           "livelihood"], ["Rural Innovation"]),
    "Data Analytics": (["analytics", "big data", "dashboard", "data platform"], ["Artificial Intelligence"]),
    "Materials Science": (["nanotechnology", "materials", "nanomaterial", "polymer", "composite"], []),
    "Water": (["water", "desalination", "wastewater", "water purification"], ["Environment"]),
}

_COMPILED = {d: [re.compile(rf"(?<![a-z]){re.escape(k)}(?![a-z])", re.I) for k in kws]
             for d, (kws, _) in TAXONOMY.items()}


def classify(text: str, top_k: int = 8) -> list[str]:
    """Direct domain hits ordered by strength."""
    scores = {}
    for d, pats in _COMPILED.items():
        hits = sum(len(p.findall(text)) for p in pats)
        if hits:
            scores[d] = hits
    return [d for d, _ in sorted(scores.items(), key=lambda x: -x[1])][:top_k]


def expand(domains: list[str]) -> list[str]:
    """Add conceptually related domains (one hop)."""
    out = list(dict.fromkeys(domains))
    for d in domains:
        for rel in TAXONOMY.get(d, ([], []))[1]:
            if rel not in out:
                out.append(rel)
    return out


# Cross-cutting technologies: shared AI/CV alone should not make a waste-management
# idea look like a strong fit for an agriculture call.
HORIZONTAL = {"Artificial Intelligence", "Computer Vision", "Data Analytics", "Internet of Things", "Electronics"}


def related_score(user_domains: list[str], scheme_domains: list[str]) -> float:
    """Sector (vertical) overlap dominates; horizontal tech overlap gives partial credit."""
    if not user_domains or not scheme_domains:
        return 0.0
    s = set(scheme_domains)
    u_vert = [d for d in user_domains if d not in HORIZONTAL]
    u_hor = [d for d in user_domains if d in HORIZONTAL]
    s_vert = s - HORIZONTAL
    vert_direct = len(set(u_vert) & s)
    vert_related = len((set(expand(u_vert)) - set(u_vert)) & s_vert)
    hor = len(set(u_hor) & s)
    if not u_vert:  # purely technology-defined idea: tech overlap is the topical signal
        return min(1.0, hor / max(1, min(len(u_hor), 3)))
    if u_vert and s_vert and not vert_direct and not vert_related:
        return min(0.25, 0.1 * hor)  # different sectors: tech overlap alone is weak evidence
    denom = max(1, min(len(u_vert) or len(u_hor), 3))
    return min(1.0, (vert_direct + 0.5 * vert_related) / denom + 0.15 * hor)


def keywords_for(domains: list[str]) -> list[str]:
    return [k for d in domains for k in TAXONOMY.get(d, ([], []))[0][:6]]


def technologies(text: str) -> list[str]:
    tech_terms = ["computer vision", "deep learning", "machine learning", "iot", "blockchain", "drone", "uav",
                  "robotics", "nlp", "lidar", "edge computing", "cloud", "upi", "rfid", "gis", "remote sensing",
                  "battery management", "genomics", "crispr", "biosensor", "3d printing", "ar/vr", "5g",
                  "embedded", "sensor", "yolo", "transformer", "satellite", "mobile app"]
    tl = text.lower()
    return [t for t in tech_terms if re.search(rf"(?<![a-z]){re.escape(t)}(?![a-z])", tl)]
