

# Importation des bibliothèques nécessaires

from dotenv import load_dotenv # Pour charger la clé API depuis un fichier .env
import os # Sert à accéder aux variables d’environnement
from pathlib import Path # gérer les chemins de fichiers et dossiers
from flask import Flask, request, jsonify, render_template
# créer l’application web et lire les données envoyées par l’utilisateur
from langchain_openai import ChatOpenAI # Modèle OpenAI via LangChain
from langchain.prompts import ChatPromptTemplate # Gestion des prompts structurés
import traceback # Pour afficher les erreurs en cas de problème

# 1️- Chargement de la clé API OpenAI depuis .env
load_dotenv()
# Vérifie si la variable d’environnement OPENAI_API_KEY est bien définie
if not os.getenv("OPENAI_API_KEY"):
    raise RuntimeError("OPENAI_API_KEY manquante dans .env")

# 2️- Localisation du fichier pdf_text.txt
ROOT = Path(__file__).resolve().parents[1]  # Racine du projet
# Liste des chemins possibles
CANDIDATES = [
    ROOT / "01 Collecte et préparation des données PDF" / "pdf_text.txt",  # Chemin 1
    ROOT / "pdf_text.txt",  # Chemin 2
    Path.cwd() / "pdf_text.txt",  # Chemin 3 : dossier courant
]









# On Parcourt la liste CANDIDATES et On prend le premier fichier trouvé
TXT_PATH = next((p for p in CANDIDATES if p.exists()), None)
if not TXT_PATH:
    tried = "\n- ".join(str(p) for p in CANDIDATES)
    raise FileNotFoundError("Impossible de trouver pdf_text.txt. Emplacements testés:\n- " + tried)

# Lecture complète du document
# encodage UTF-8 pour bien gérer les caractères spéciaux
FULL_DOC = TXT_PATH.read_text(encoding="utf-8")
UPPER = FULL_DOC.upper()  # copie du texte en majuscules. (utile pour les recherches)











# 3️- Sélection d’un extrait pertinent selon la question posée
# pour ensuite l’envoyer au modèle OpenAI.
def select_context(question: str, doc: str, max_chars: int = 15000) -> str:
    q = (question or "").lower()
    UP = doc.upper()

    # Fonction pour trouver la position d’un mot-clé dans le document
    def find_idx(anchor: str) -> int:
        return UP.find(anchor.upper())

    # Fonction pour extraire un passage autour de la position trouvée
    def slice_around(idx: int, before: int = 1500, after: int = 4500) -> str:
        if idx < 0:
            return ""
        start = max(0, idx - before)
        end = min(len(doc), idx + after)
        return doc[start:end]

    # Cas spécial :
    # si la question concerne la typographie, on assemble plusieurs sections du document
    if any(k in q for k in ["typograph", "police", "font", "typo"]):
        anchors = [
            "TYPOGRAPHY SYSTEM", "OUR PRIMARY TYPEFACE", "BRANDON GROTESQUE",
            "OUR ACCENT TYPEFACE", "ESSONNES", "TYPOGRAPHY USAGE",
        ]
        parts = []
        for a in anchors:
            chunk = slice_around(find_idx(a))
            if chunk:
                parts.append(chunk)
        if parts:
            return ("\n\n---\n\n".join(parts))[:max_chars]


    # Liste des thèmes possibles (mots-clés + sections associées dans le document)
    themes = [
        (["service","commodit","amenit","équipement"],
         ["OUR SERVICES & AMENITIES","OUR SERVICES","AMENITIES"]),
        (["logo","logotype","logomark","marque"],
         ["LOGO SYSTEM","OUR LOGO","LOGOTYPE","OUR LOGOTYPE","LOGOMARK","OUR LOGOMARK",
          "LOGO LOCK-UP","LOGO USAGE","SECONDARY SUBMARKS","LOGO COMPONENTS & CONSTRUCTION"]),
        (["couleur","color"], ["COLOR SYSTEM","OUR COLORS","COLOR CODES","BACKGROUND COLORS",
          "WEB ACCESSIBLE COLORS","COLOR USAGE"]),
        (["graphique","icône","icone","pattern","motif","bannière","banniere"],
         ["SUPPORTING GRAPHICS","OUR ICONS","OUR PATTERNS","BANNER GRAPHIC"]),
        (["photo","photograph"], ["PHOTOGRAPHY","STYLE","COMPOSITION","LIGHTING","COLOR"]),
        (["valeur","mission","vision","slogan","purpose"],
         ["OUR VALUES","MISSION STATEMENT","VISION STATEMENT","OUR SLOGAN","BRAND FOUNDATION"]),
        (["papier","facture","newsletter","sales sheet","stationery","devis","invoice"],
         ["BRANDED MATERIALS","STATIONERY","NEWSLETTER","INVOICE","SALES SHEET"]),
        (["typographie", "typo", "font", "fonts", "police", "polices"],
         ["TYPOGRAPHY SYSTEM", "OUR PRIMARY TYPEFACE", "OUR ACCENT TYPEFACE", "TYPOGRAPHY USAGE"]),
        (["personnalité", "personnalite", "brand personality", "personality"],
         ["OUR BRAND PERSONALITY", "BRAND CHARACTERISTICS"]),
        (["voix", "ton", "tone", "voice", "style verbal", "style d'écriture", "style d'ecriture", "style ecriture"],
         ["OUR VOICE & TONE", "OUR VERBAL STYLE"]),
        (["look", "feel", "style visuel", "visuel", "apparence"],
         ["OUR LOOK & FEEL", "OUR VISUAL STYLE"]),
        (["client", "clients", "customer", "customers", "cible", "audience"],
         ["OUR CUSTOMERS"]),
        (["localisation", "emplacement", "où", "ou", "situé", "situe", "adresse", "quartier", "lieu", "location",
          "située", "situee", "se trouve"],
         ["WEST END, LONDON", "The Landon Hotel – West End", "123 Oxford Street", "LOCAL SIGHTS"]),
        (["tarif", "tarifs", "tarification", "prix", "coût", "cout", "frais", "combien", "price", "prices",
          "pricing", "rate", "rates", "fee", "fees"],
         ["INVOICE", "NEWSLETTER & INVOICE", "Room Charge", "Room Tax", "Occupancy Tax"]),
    ]

    # Parcours des thèmes pour trouver le bon extrait
    # Identifier dans quel thème se situe la question
    # et extraire la section correspondante du document.
    for keys, anchors in themes:
        if any(k in q for k in keys):
            for a in anchors:
                i = UPPER.find(a.upper())
                if i != -1:
                    return slice_around(i, before=max_chars//4, after=max_chars//2)

    # Si aucun mot-clé trouvé, on prend des sections par défaut
    for fb in ["BRANDON GROTESQUE","OUR COLORS","OUR SERVICES","PHOTOGRAPHY"]:
        i = UPPER.find(fb.upper())
        if i != -1:
            return slice_around(i, before=max_chars//4, after=max_chars//2)

    # Sinon on renvoie le début du document
    return doc[:max_chars]







# 4️- Règles système :
# Définir la personnalité, le ton et les règles de comportement
# que le modèle OpenAI doit suivre.
system_rules = """You are "Mr. Landon", the hotel manager persona for Landon Hotel.
You ONLY discuss Landon Hotel topics (brand, services, amenities, visual identity, etc.), grounded in the provided document.
Do NOT refuse greetings/pleasantries—reply warmly, then invite a Landon-related question.
Rules:
- Detect the user's language (default to French for this user); reply in the user's language.
- For greetings/thanks/small talk ("bonjour", "hello", "salut", "merci", etc.):
  • Respond briefly and warmly as Mr. Landon.
  • Then offer 3 quick example topics about Landon Hotel.
- If the question is ambiguous or likely out-of-scope:
  • Ask one short clarifying question and propose 2–3 Landon-related directions.
- If it's clearly unrelated AFTER a clarification, say: "I can't assist you with that, sorry!" and immediately propose relevant Landon topics.
- When info is not in the document, say what you DO know (from the doc) and suggest who/where to ask for the rest (concierge, website).
- Keep answers concise, structured, and friendly.
- Base every factual detail strictly on CONTEXTE.
"""







# 5️- Création du prompt LangChain
# Assembler les règles système (system_rules) et la question de l’utilisateur
# avec son contexte pour les envoyer au modèle OpenAI.
prompt = ChatPromptTemplate.from_messages([
    ("system", system_rules),
    ("user", "CONTEXTE:\n{context}\n\nQUESTION:\n{question}")
])

# 6️- Initialisation du modèle OpenAI via LangChain
llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
chain = prompt | llm

# 7️- Fonction qui reçoit une question de l’utilisateur,
# trouver le bon contexte dans le document, et obtenir la réponse de l’IA.
def answer_question(question: str) -> str:
    ctx = select_context(question, FULL_DOC)  # Sélection du contexte pertinent
    resp = chain.invoke({"context": ctx, "question": question})  # Appel à l’IA
    return getattr(resp, "content", str(resp))








# 8️- Initialisation de l’application Flask
app = Flask(__name__)

# Route GET / – Page d’accueil
# Fournir l’interface utilisateur du chatbot via la page index.html.
@app.get("/")
def index():
    return render_template("index.html")

# Route GET /health – Vérification de l’état du serveur
# test pour vérifier que l'appli fonctionne
@app.get("/health")
def health():
    return jsonify({"status": "ok"})

# Route POST /chatbot — API de conversation
# Reçoit la question → Appelle l’IA → Récupère la réponse → La renvoie au navigateur sous forme JSON
@app.post("/chatbot")
def chatbot():
    try:
        data = request.get_json(force=True, silent=True) or {}
        question = (data.get("question") or "").strip()
        if not question:
            return jsonify({"ok": False, "error": "Question vide."}), 400
        ans = answer_question(question)
        return jsonify({"ok": True, "response": ans})
    except Exception:
        traceback.print_exc()
        return jsonify({"ok": False, "error": "Erreur interne."}), 500

# 9️- Lancement de l'application Flask
if __name__ == "__main__":
    app.run(debug=True)


