"""Generates docs/VeriClaim_Rapport.pdf -- the short presentation BRIEF.md's "Livrables
attendus" asks for (approche, architecture, resultats). Not part of the graded pipeline:
needs `pip install reportlab` separately (not a `vericlaim` runtime dependency), and is not
covered by `make lint`/`make test`. Pulls real numbers from results/metrics.json rather
than hardcoding them, so the report can't silently drift from the actual pipeline output.

Run: python3 docs/build_report.py  (or `make report`)
"""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = REPO_ROOT / "results" / "metrics.json"
OUTPUT_PATH = REPO_ROOT / "docs" / "VeriClaim_Rapport.pdf"

_GREEN = colors.HexColor("#1b5e20")
_AMBER = colors.HexColor("#7a5c00")
_RED = colors.HexColor("#7a1020")
_GREY = colors.HexColor("#555555")

_ROUTE_COLOR = {"automatic": _GREEN, "human_review": _AMBER, "fraud_review": _RED}


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="VCTitle",
            parent=styles["Title"],
            fontSize=22,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCSubtitle",
            parent=styles["Normal"],
            fontSize=12,
            textColor=_GREY,
            alignment=TA_CENTER,
            spaceAfter=18,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCH1",
            parent=styles["Heading1"],
            fontSize=15,
            spaceBefore=9,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCH2",
            parent=styles["Heading2"],
            fontSize=12,
            spaceBefore=6,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCBody",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCMuted",
            parent=styles["Normal"],
            fontSize=9,
            textColor=_GREY,
            leading=12,
        )
    )
    return styles


def _load_metrics() -> dict:
    if not METRICS_PATH.exists():
        raise FileNotFoundError(f"{METRICS_PATH} missing -- run `make eval` first.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _bullets(items: list[str], styles) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph(item, styles["VCBody"]), spaceBefore=2) for item in items],
        bulletType="bullet",
        leftIndent=14,
    )


def _case_table(metrics: dict, styles) -> Table:
    header = ["Dossier", "Decision", "Route", "Risque fraude", "Citations"]
    rows = [header]
    for case in metrics["cases"]:
        rows.append(
            [
                case["claim_id"],
                case["decision"],
                case["route"],
                case["fraud_risk"],
                "OK" if case["citations_ok"] else "MANQUANTE",
            ]
        )
    table = Table(rows, colWidths=[3.1 * cm, 3.0 * cm, 3.2 * cm, 3.0 * cm, 2.5 * cm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f8")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for i, case in enumerate(metrics["cases"], start=1):
        route_color = _ROUTE_COLOR.get(case["route"], colors.black)
        style.append(("TEXTCOLOR", (2, i), (2, i), route_color))
    table.setStyle(TableStyle(style))
    return table


def _confusion_table(matrix: dict) -> Table:
    buckets = ("low", "unknown", "high")
    rows = [["attendu \\ predit", *buckets]]
    for expected in buckets:
        row = matrix.get(expected, {})
        rows.append([expected, *(str(row.get(b, 0)) for b in buckets)])
    table = Table(rows, colWidths=[3.5 * cm] + [2.2 * cm] * 3)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    return table


def _perturbation_table(perturbations: list[dict]) -> Table:
    rows = [["Perturbation", "Decision", "Route", "Resultat"]]
    for p in perturbations:
        rows.append([p["name"], p["decision"], p["route"], "PASS" if p["passed"] else "FAIL"])
    table = Table(rows, colWidths=[4.5 * cm, 3.5 * cm, 3.5 * cm, 2.5 * cm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
    ]
    for i, p in enumerate(perturbations, start=1):
        style.append(("TEXTCOLOR", (3, i), (3, i), _GREEN if p["passed"] else _RED))
    table.setStyle(TableStyle(style))
    return table


def build(output_path: Path | None = None) -> Path:
    output_path = output_path or OUTPUT_PATH
    metrics = _load_metrics()
    styles = _styles()
    story = []

    story.append(Paragraph("VeriClaim", styles["VCTitle"]))
    story.append(
        Paragraph(
            "Triage multimodal de sinistres auto -- niveau Advanced du hackathon "
            "HackShield Graduate 2026 (Data &amp; AI Challenge)",
            styles["VCSubtitle"],
        )
    )

    story.append(Paragraph("1. Presentation generale", styles["VCH1"]))
    story.append(
        Paragraph(
            "VeriClaim recoit un dossier de sinistre automobile multimodal (formulaire, "
            "images de dommages, devis de reparation) et produit un dossier de decision "
            "tracable : une determination de couverture appuyee sur des citations du "
            "contrat, un score de risque de fraude explicable et un projet de lettre de "
            "reglement en francais. Prototype de recherche ; VeriClaim Mutual est fictif "
            "et toutes les donnees sont synthetiques.",
            styles["VCBody"],
        )
    )

    story.append(Paragraph("2. Architecture", styles["VCH1"]))
    story.append(
        Paragraph(
            "Chaine multimodale complete, orchestration parallele par un coordinateur "
            "qui est du code (jamais un modele de langage), arbitre aveugle aux pieces "
            "brutes, portail de revue et tableau de bord d'evaluation : le perimetre "
            "complet du niveau Advanced (BRIEF.md).",
            styles["VCBody"],
        )
    )
    story.append(Paragraph("Graphe statique (orchestrator.py) :", styles["VCH2"]))
    story.append(
        Paragraph(
            "validation &rarr; agents specialistes formulaire / document / image (paralleles) "
            "&rarr; agregateur de fraude / auditeur de coherence (paralleles) "
            "&rarr; recherche des clauses contractuelles &rarr; arbitre aveugle "
            "&rarr; redacteur de lettre",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        _bullets(
            [
                "<b>EvidenceStore</b> : frontiere de schema typee (Pydantic + JSON Schema) -- "
                "les specialistes y ecrivent, les agents en aval ne lisent que cet espace.",
                "<b>Arbitre aveugle</b> (<font face='Courier'>arbiter.py</font>) : une seule "
                "entree, l'<font face='Courier'>EvidenceStore</font> -- aucun import de "
                "fichier/IO, verifie par un test au niveau AST et par un test qui supprime "
                "tous les fichiers bruts avant de rejouer la decision.",
                "<b>Validateur de citations</b> : toute citation d'identifiant inexistant est "
                "rejetee explicitement (<font face='Courier'>citation_invalid</font>), "
                "jamais corrigee en silence.",
                "<b>5 etats d'erreur nommes</b> (invalid_input, low_quality, "
                "extraction_failed, citation_invalid, needs_human_review) -- le graphe va "
                "toujours jusqu'au bout, une panne devient un etat observable, pas un crash.",
                "<b>Portail + tableau de bord</b> : page statique auto-suffisante "
                "(<font face='Courier'>make portal</font>) et application Next.js / "
                "TypeScript / Tailwind pour le jury (<font face='Courier'>frontend/</font>) : "
                "les 4 dossiers, le parcours complet, le depot d'un nouveau dossier via "
                "l'API locale (<font face='Courier'>make api</font>) -- citations toujours "
                "resolues vers leur texte reel.",
            ],
            styles,
        )
    )

    story.append(
        Paragraph("3. Choix techniques : deterministe plutot que probabiliste", styles["VCH1"])
    )
    story.append(
        Paragraph(
            "Le systeme tourne par defaut entierement en Python deterministe, sans cle "
            "API ni appel LLM, partout ou une regle suffit (voir "
            "<font face='Courier'>docs/decisions.md</font> pour le detail par "
            "milestone) :",
            styles["VCBody"],
        )
    )
    story.append(
        _bullets(
            [
                "Un seul domaine possible (<font face='Courier'>\"auto\"</font>) dans le "
                "schema -> une assertion, pas un classifieur zero-shot.",
                "5 clauses contractuelles connues -> une table de correspondance "
                "deterministe, pas de BM25/dense retrieval.",
                "Score de fraude : 4 signaux nommes et ponderes, documentes "
                "individuellement -- jamais presente comme une preuve "
                "(\"signaux de risque\", jamais \"fraude detectee\").",
                "Image : les regles d'abord -- les SVG de demonstration sont lus par un "
                "lexique de zones/couleurs ; seule une image que les regles ne savent pas "
                "lire passe au modele de vision local (voir "
                "<font face='Courier'>docs/limits.md</font>).",
            ],
            styles,
        )
    )
    story.append(
        Paragraph(
            "<b>Couche LLM optionnelle</b> (modeles locaux via Ollama, <font face='Courier'>/"
            "pick-model</font>) : un arbitre, une analyse d'image raster et une lettre "
            "alternatifs, chacun avec son propre filet de securite deterministe -- "
            "citations verifiees et regenerees (max 2 essais, <font face='Courier'>"
            "citation_invalid</font> sinon), lettre rejetee si elle echoue une regle "
            "(preuve de fraude, clause non citee), vocabulaire d'image ferme identique au "
            "chemin SVG. Arbitre et lettre : seulement sur demande ; vision : active par "
            "defaut, mais uniquement pour ce que les regles ne savent pas lire. Aucune API "
            "cloud, et <font face='Courier'>make test</font>/"
            "<font face='Courier'>make eval</font> n'appellent jamais de modele.",
            styles["VCBody"],
        )
    )

    story.append(Paragraph("4. Resultats sur les 4 cas synthetiques", styles["VCH1"]))
    story.append(
        Paragraph(
            "Les 4 cas de <font face='Courier'>data/synthetic-dataset</font> reproduisent "
            "exactement le comportement attendu, verifie par <font face='Courier'>make run"
            "</font> et par la suite de tests :",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(_case_table(metrics, styles))

    story.append(Paragraph("5. Mesures d'evaluation", styles["VCH1"]))
    story.append(
        Paragraph(
            "<b>Dev set uniquement</b> : ces 4 cas sont les seules donnees labelisees de "
            "cette session, utilisees pendant tout le developpement -- pas un held-out set "
            "separe. Dit explicitement ici plutot que presente comme une generalisation "
            "(voir <font face='Courier'>results/report.md</font>, <font face='Courier'>"
            "docs/limits.md</font>).",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        _bullets(
            [
                f"Exactitude decision : <b>{metrics['decision_accuracy']:.0%}</b>",
                f"Exactitude routage : <b>{metrics['route_accuracy']:.0%}</b>",
                f"Exactitude risque de fraude : <b>{metrics['fraud_confusion_accuracy']:.0%}</b>",
                f"Taux de citation invalide : <b>{metrics['invalid_citation_rate']:.0%}</b> "
                "(doit etre 0%)",
                f"Latence moyenne par dossier : <b>{metrics['latency_mean_ms']:.2f} ms</b> "
                "(Python deterministe, sans appel LLM/reseau)",
            ],
            styles,
        )
    )
    story.append(Paragraph("Matrice de confusion (risque de fraude)", styles["VCH2"]))
    story.append(_confusion_table(metrics["fraud_confusion_matrix"]))
    story.append(Paragraph("Perturbations (variantes du dev set)", styles["VCH2"]))
    story.append(_perturbation_table(metrics["perturbations"]))
    story.append(
        Paragraph(
            "Precision/rappel/F1 ne sont pas calcules a 4 cas labelises : a cette echelle "
            "ce serait un ratio de petits entiers qui parait plus rigoureux qu'il ne l'est. "
            "La matrice de confusion ci-dessus est la version honnete de la meme "
            "information.",
            styles["VCMuted"],
        )
    )

    story.append(Paragraph("6. Limites connues et prochaines etapes", styles["VCH1"]))
    story.append(
        _bullets(
            [
                "Pas de held-out set separe cette session (prochaine etape prioritaire).",
                "Couche LLM optionnelle (modeles locaux Ollama, roles arbitre/vision/lettre) : "
                "jamais requise, <font face='Courier'>make test</font>/"
                "<font face='Courier'>make run</font> restent 100% deterministes sans modele. "
                "Pas d'agent audio (BONUS, aucune donnee encore disponible).",
                "Image : le modele de vision local lit 2 dessins de demonstration sur 3 "
                "et peut choisir une zone connue a tort ; il ne sert donc que pour ce que "
                "les regles ne savent pas lire, sinon "
                "<font face='Courier'>extraction_failed</font>.",
                "Portail : API locale minimale (bibliotheque standard, 127.0.0.1, sans "
                "authentification) et dossiers deposes dans "
                "<font face='Courier'>data/inbox/</font>, sans base de donnees : fait pour "
                "une demonstration sur une seule machine.",
            ],
            styles,
        )
    )

    story.append(Paragraph("Pour aller plus loin", styles["VCH2"]))
    story.append(
        Paragraph(
            "<font face='Courier'>make install &amp;&amp; make test</font> -- "
            "<font face='Courier'>make run CLAIM=CLM-SYN-001</font> -- "
            "<font face='Courier'>make eval</font> -- "
            "<font face='Courier'>make portal</font> -- "
            "<font face='Courier'>make api</font> + <font face='Courier'>make web</font>. "
            "Detail complet : "
            "<font face='Courier'>README.md</font>, <font face='Courier'>docs/decisions.md"
            "</font>, <font face='Courier'>docs/limits.md</font>, "
            "<font face='Courier'>docs/demo-script.md</font>.",
            styles["VCBody"],
        )
    )

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=1.7 * cm,
        rightMargin=1.7 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.3 * cm,
        title="VeriClaim -- Rapport",
        author="VeriClaim team",
    )
    doc.build(story)
    return output_path


if __name__ == "__main__":
    path = build()
    print(f"wrote {path}")
