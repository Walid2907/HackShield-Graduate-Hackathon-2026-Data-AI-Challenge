"""Generates docs/VeriClaim_Rapport.pdf -- the short presentation BRIEF.md's "Livrables
attendus" asks for (approche, architecture, résultats). French text with accents
(Helvetica's WinAnsi encoding covers them). Not part of the graded pipeline:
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
    KeepTogether,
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
    header = ["Dossier", "Décision", "Orientation", "Risque", "Références"]
    rows = [header]
    for case in metrics["cases"]:
        rows.append(
            [
                case["claim_id"],
                case["decision"],
                case["route"],
                case["fraud_risk"],
                "valides" if case["citations_ok"] else "manquantes",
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
    rows = [["attendu \\ prédit", *buckets]]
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
    rows = [["Piège", "Décision", "Orientation", "Résultat"]]
    for p in perturbations:
        rows.append([p["name"], p["decision"], p["route"], "déjoué" if p["passed"] else "échec"])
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
    code = "<font face='Courier'>{}</font>".format
    auto = code('"auto"')

    story.append(Paragraph("VeriClaim", styles["VCTitle"]))
    story.append(
        Paragraph(
            "Tri multimodal des sinistres automobiles -- niveau Advanced du hackathon "
            "HackShield Graduate 2026 (Data &amp; AI Challenge)",
            styles["VCSubtitle"],
        )
    )

    story.append(Paragraph("1. Présentation générale", styles["VCH1"]))
    story.append(
        Paragraph(
            "VeriClaim reçoit un dossier de sinistre automobile multimodal (formulaire, "
            "images des dommages, devis de réparation) et produit un dossier de décision "
            "traçable : une décision de couverture appuyée sur des citations du contrat, "
            "un score de risque de fraude explicable et un projet de lettre de règlement "
            "en français. Prototype de recherche ; VeriClaim Mutual est fictif et toutes "
            "les données sont synthétiques.",
            styles["VCBody"],
        )
    )

    story.append(Paragraph("2. Architecture", styles["VCH1"]))
    story.append(
        Paragraph(
            "Chaîne multimodale complète, orchestration parallèle par un coordinateur qui "
            "est du code (jamais un modèle de langage), arbitre aveugle aux pièces brutes, "
            "portail de revue et tableau de bord d'évaluation : le périmètre complet du "
            "niveau Advanced (BRIEF.md).",
            styles["VCBody"],
        )
    )
    story.append(Paragraph("Graphe statique (orchestrator.py) :", styles["VCH2"]))
    story.append(
        Paragraph(
            "contrôle d'entrée &rarr; agents spécialisés formulaire / devis / image / audio "
            "(en parallèle) &rarr; signaux de risque / audit de cohérence (en parallèle) "
            "&rarr; articles du contrat &rarr; arbitre aveugle &rarr; vérification des "
            "citations &rarr; rédacteur de lettre",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        _bullets(
            [
                "<b>EvidenceStore</b> : frontière de schéma typée (Pydantic + JSON Schema) -- "
                "les spécialistes y écrivent, les étapes en aval ne lisent que cet espace.",
                f"<b>Arbitre aveugle</b> ({code('arbiter.py')}) : une seule entrée, "
                f"l'{code('EvidenceStore')} -- aucun import de fichier/IO, vérifié par un "
                "test au niveau AST et par un test qui supprime tous les fichiers bruts "
                "avant de rejouer la décision.",
                "<b>Validateur de citations</b> : toute citation d'identifiant inexistant est "
                f"rejetée explicitement ({code('citation_invalid')}), jamais corrigée en "
                "silence.",
                "<b>5 états d'erreur nommés</b> (invalid_input, low_quality, "
                "extraction_failed, citation_invalid, needs_human_review) -- le graphe va "
                "toujours jusqu'au bout, une panne devient un état observable, pas un crash.",
                f"<b>Portail du jury</b> : application Next.js / TypeScript / Tailwind "
                f"({code('frontend/')}) -- les 4 dossiers, le parcours complet, le dépôt "
                f"d'un nouveau dossier via l'API locale ({code('make api')}) -- et page "
                f"statique auto-suffisante ({code('make portal')}). Citations toujours "
                "résolues vers leur texte réel.",
            ],
            styles,
        )
    )

    story.append(
        Paragraph("3. Choix techniques : déterministe plutôt que probabiliste", styles["VCH1"])
    )
    story.append(
        Paragraph(
            "Le système tourne en Python déterministe, sans clé API ni appel à un modèle, "
            f"partout où une règle suffit (détail par étape : {code('docs/decisions.md')}) :",
            styles["VCBody"],
        )
    )
    story.append(
        _bullets(
            [
                f"Un seul domaine possible ({auto}) dans le schéma : une "
                "assertion, pas un classifieur zero-shot.",
                "5 articles de contrat connus : une table de correspondance déterministe, "
                "pas de recherche BM25/dense.",
                "Score de fraude : 4 signaux nommés et pondérés, documentés un par un -- "
                "jamais présenté comme une preuve (« signaux de risque », jamais « fraude "
                "détectée »).",
                "Images : les règles d'abord -- les dessins de démonstration sont lus par un "
                "lexique de zones et de couleurs ; seule une image que les règles ne savent "
                f"pas lire passe au modèle de vision local (voir {code('docs/limits.md')}).",
            ],
            styles,
        )
    )
    story.append(
        Paragraph(
            f"<b>Modèles locaux</b> (Ollama sur la machine, {code('/pick-model')}, licences "
            f"Apache-2.0/MIT dans {code('models/')}) : un arbitre, une lecture d'image et "
            "une lettre alternatifs, chacun sous le même filet de sécurité -- citations "
            f"vérifiées et régénérées (2 essais au plus, sinon {code('citation_invalid')}), "
            "lettre rejetée si elle enfreint une règle (accusation de fraude, article non "
            "cité), vocabulaire d'image fermé. Arbitre et lettre : seulement sur demande ; "
            "vision : active par défaut, mais seulement pour ce que les règles ne savent "
            f"pas lire. Aucune API cloud ; {code('make test')} et {code('make eval')} "
            "n'appellent jamais de modèle.",
            styles["VCBody"],
        )
    )

    story.append(
        KeepTogether(
            [
                Paragraph("4. Résultats sur les 4 cas synthétiques", styles["VCH1"]),
                Paragraph(
                    f"Les 4 cas de {code('data/synthetic-dataset')} reproduisent exactement "
                    f"le comportement attendu, vérifié par {code('make run')} et par la "
                    "suite de tests :",
                    styles["VCBody"],
                ),
                Spacer(1, 4),
                _case_table(metrics, styles),
            ]
        )
    )

    story.append(Paragraph("5. Mesures d'évaluation", styles["VCH1"]))
    story.append(
        Paragraph(
            "<b>Jeu de développement uniquement</b> : ces 4 cas sont les seules données "
            "étiquetées, utilisées pendant tout le développement -- pas un jeu de test "
            "séparé. Dit explicitement ici plutôt que présenté comme une généralisation "
            f"(voir {code('results/report.md')}, {code('docs/limits.md')}).",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        _bullets(
            [
                f"Décisions exactes : <b>{metrics['decision_accuracy']:.0%}</b>",
                f"Orientations exactes : <b>{metrics['route_accuracy']:.0%}</b>",
                f"Niveaux de risque exacts : <b>{metrics['fraud_confusion_accuracy']:.0%}</b>",
                f"Citations invalides : <b>{metrics['invalid_citation_rate']:.0%}</b> "
                "(doit être 0 %)",
                f"Latence moyenne par dossier : <b>{metrics['latency_mean_ms']:.2f} ms</b> "
                "(Python déterministe, sans appel de modèle ni réseau)",
            ],
            styles,
        )
    )
    story.append(
        KeepTogether(
            [
                Paragraph("Matrice de confusion (risque de fraude)", styles["VCH2"]),
                _confusion_table(metrics["fraud_confusion_matrix"]),
            ]
        )
    )
    story.append(
        KeepTogether(
            [
                Paragraph("Pièges (variantes du jeu de développement)", styles["VCH2"]),
                _perturbation_table(metrics["perturbations"]),
            ]
        )
    )
    story.append(
        Paragraph(
            "Précision, rappel et F1 ne sont pas calculés sur 4 cas étiquetés : à cette "
            "échelle, ce serait un ratio de petits entiers qui paraît plus rigoureux qu'il "
            "ne l'est. La matrice de confusion ci-dessus est la version honnête de la même "
            "information.",
            styles["VCMuted"],
        )
    )

    story.append(Paragraph("6. Limites connues et prochaines étapes", styles["VCH1"]))
    story.append(
        _bullets(
            [
                "Pas de jeu de test séparé (prochaine étape prioritaire).",
                "Les modèles locaux ne sont jamais requis : "
                f"{code('make test')} et {code('make run')} sur les dossiers de "
                "démonstration restent 100 % déterministes sans modèle. Pas d'agent audio "
                "(BONUS, aucune donnée audio disponible).",
                "Images : le modèle de vision local lit 2 dessins de démonstration sur 3 et "
                "peut choisir à tort une zone connue ; il ne sert donc que pour ce que les "
                f"règles ne savent pas lire, sinon {code('extraction_failed')}.",
                "Portail : API locale minimale (bibliothèque standard, 127.0.0.1, sans "
                f"authentification) et dossiers déposés dans {code('data/inbox/')}, sans "
                "base de données : fait pour une démonstration sur une seule machine.",
            ],
            styles,
        )
    )

    story.append(Paragraph("Pour aller plus loin", styles["VCH2"]))
    story.append(
        Paragraph(
            f"{code('make install &amp;&amp; make test')} -- "
            f"{code('make run CLAIM=CLM-SYN-001')} -- {code('make eval')} -- "
            f"{code('make api')} + {code('make web')}. Vidéo de démonstration : "
            f"{code('demo/vericlaim-demo.mp4')}. Détail complet : {code('README.md')}, "
            f"{code('docs/decisions.md')}, {code('docs/limits.md')}, "
            f"{code('docs/demo-script.md')}.",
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
