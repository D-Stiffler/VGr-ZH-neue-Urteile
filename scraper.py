import os
import re
import html
from datetime import datetime, timedelta
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
import pytz

# -------- Settings --------
BASE_URL = "https://vgrzh.djiktzh.ch"
SEARCH_URL = f"{BASE_URL}/cgi-bin/nph-omniscgi.exe"
OUTPUT_HTML = os.path.join(os.getcwd(), "index.html")
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; VGZHScraper/1.0)"
}
REQUEST_TIMEOUT = 30

# -------- Regex patterns --------
judge_block_pattern = (
    r"Mitwirkend:\s*(?:Verwaltungsrichter(?:in)?|Abteilungspräsident(?:in)?|"
    r"Gerichtspräsident(?:in)?)[\s\S]+?(?=Gerichtsschreiber)"
)
clerk_pattern = r"Gerichtsschreiber(?:in)?\s+([A-ZÄÖÜ][^.]+)\."
decision_pattern = r"\b[A-Z]{2,3}\.\d{4}\.\d{5}\b"
decision_date_pattern = r"vom\s+(.+?)\s+Spruchkörper"
section_pattern = r"Spruchkörper:\s*(.*?)(?=\s*/|\s*Weiterzug:|$)"
weight_pattern = r"Gewichtung:\s*([1-5])"
rechtsgebiet_pattern = r"Rechtsgebiet:\s*(.+?)\s*Betreff"
betreff_pattern = r", betreffend\s+(.+?),\s+hat sich ergeben"
length_pattern = (
    r"hat sich ergeben:(.+?)(?=Demgemäss erkennt|Demgemäss verfügt|"
    r"Demgemäss beschliesst|Der Einzelrichter erkennt|Der Einzelrichter verfügt|"
    r"Die Einzelrichterin erkennt|Die Einzelrichterin verfügt)"
)
dispositiv_pattern = (
    r"(Demgemäss erkennt|Demgemäss verfügt|Demgemäss beschliesst|"
    r"Der Einzelrichter erkennt|Der Einzelrichter verfügt|"
    r"Die Einzelrichterin erkennt|Die Einzelrichterin verfügt)"
    r"(.+?)(?=Total der Kosten)"
)


def scrape_for_date(pub_date_ddmmyyyy: str):
    """Scrape one publication date and return a list of decision rows."""

    params = {
        "OmnisPlatform": "WINDOWS",
        "WebServerUrl": "",
        "WebServerScript": "/cgi-bin/nph-omniscgi.exe",
        "OmnisLibrary": "JURISWEB",
        "OmnisClass": "rtFindinfoWebHtmlService",
        "OmnisServer": "JURISWEB,127.0.0.1:7000",
        "Schema": "ZH_VG_WEB",
        "Parametername": "WWW",
        "Aufruf": "search",
        "cTemplate": "standard/results/resultpage.fiw",
        "cTemplateSuchkriterien": "standard/results/searchcriteriarow.fiw",
        "cTemplate_SuchstringValidateError": "standard/search.fiw",
        "cSprache": "GER",
        "cGeschaeftsart": "",
        "cGeschaeftsjahr": "",
        "cGeschaeftsnummer": "",
        "dEntscheiddatum": "",
        "bHasEntscheiddatumBis": "0",
        "dEntscheiddatumBis": "",
        "dPublikationsdatum": "",
        "bHasPublikationsdatumBis": "0",
        "dPublikationsdatumBis": "",
        "dErstPublikationsdatum": pub_date_ddmmyyyy,
        "bHasErstPublikationsdatumBis": "0",
        "dErstPublikationsdatumBis": "",
        "cSuchstringZiel": "F37_HTML",
        "cSuchstring": "",
        "nAnzahlTrefferProSeite": "100",
        "nSeite": "1",
    }

    print(f"\n=== Suche für Publikationsdatum {pub_date_ddmmyyyy} ===")
    response = requests.get(
        SEARCH_URL,
        params=params,
        headers=REQUEST_HEADERS,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    print("Suchrequest HTTP-Status:", response.status_code)
    print("Suchrequest URL:", response.url)
    print("Suchrequest Content-Type:", response.headers.get("Content-Type"))

    soup = BeautifulSoup(response.content, "html.parser")
    page_title = soup.title.get_text(strip=True) if soup.title else "Kein Seitentitel"
    print("Suchseite:", page_title)

    # Absolute URLs korrekt zusammensetzen und doppelte Links entfernen.
    links = list(dict.fromkeys(
        urljoin(response.url, a["href"])
        for a in soup.find_all("a", href=True)
        if "F30_KEY" in a["href"]
    ))
    print("Gefundene F30_KEY-Links:", len(links))

    if not links:
        print("Keine Urteilslinks gefunden.")
        print("Textauszug der Suchseite:", soup.get_text(" ", strip=True)[:1000])

    rows = []

    for link in links:
        try:
            decision_response = requests.get(
                link,
                headers=REQUEST_HEADERS,
                timeout=REQUEST_TIMEOUT,
            )
            decision_response.raise_for_status()

            # Die Entscheiddatenbank liefert teilweise ISO-8859-1-kodierte Seiten.
            decision_response.encoding = "ISO-8859-1"
            decision_soup = BeautifulSoup(decision_response.text, "html.parser")

            text = decision_soup.get_text(" ", strip=True)
            text = re.sub(r"\s+", " ", text)

            # Debug-Ausgabe: zeigt, was beim einzelnen Entscheid tatsächlich ankommt.
            page_title = (
                decision_soup.title.get_text(strip=True)
                if decision_soup.title else "Kein Seitentitel"
            )
            print("\n--- EINZELNER ENTSCHEID ---")
            print("URL:", decision_response.url)
            print("HTTP-Status:", decision_response.status_code)
            print("Seitentitel:", page_title)
            print("Textlänge:", len(text))
            print("Textanfang:", text[:800])
            print("---------------------------")

            # Richterinnen und Richter
            judges = None
            judge_match = re.search(judge_block_pattern, text, flags=re.IGNORECASE)
            if judge_match:
                raw = judge_match.group(0)
                raw = re.sub(r"Mitwirkend:\s*", "", raw, flags=re.IGNORECASE)
                raw = re.sub(
                    r"(Verwaltungsrichter(?:in)?|Abteilungspräsident(?:in)?|"
                    r"Gerichtspräsident(?:in)?)",
                    "",
                    raw,
                    flags=re.IGNORECASE,
                )
                judges = [
                    name.strip()
                    for name in re.split(r",| und ", raw)
                    if name.strip()
                ]

            # Gerichtsschreiber/in
            clerk_match = re.search(clerk_pattern, text, flags=re.IGNORECASE)
            clerk = clerk_match.group(1).strip() if clerk_match else None

            # Geschäftsnummer
            decision_number_match = re.search(decision_pattern, text)
            decision_number = (
                decision_number_match.group(0)
                if decision_number_match else None
            )

            # Entscheiddatum
            decision_date_match = re.search(
                decision_date_pattern, text, flags=re.IGNORECASE
            )
            decision_date = (
                decision_date_match.group(1).strip()
                if decision_date_match else None
            )

            # Abteilung / Spruchkörper
            section_match = re.search(
                section_pattern, text, flags=re.IGNORECASE
            )
            section = (
                section_match.group(1).strip()
                if section_match and section_match.group(1).strip()
                else None
            )

            # Gewichtung
            weight_match = re.search(weight_pattern, text, flags=re.IGNORECASE)
            weight = weight_match.group(1) if weight_match else None

            # Rechtsgebiet
            rechtsgebiet_match = re.search(
                rechtsgebiet_pattern, text, flags=re.IGNORECASE
            )
            rechtsgebiet = (
                rechtsgebiet_match.group(1).strip()
                if rechtsgebiet_match else None
            )

            # Betreff
            betreff_match = re.search(
                betreff_pattern,
                text,
                flags=re.IGNORECASE | re.DOTALL,
            )
            betreff = betreff_match.group(1).strip() if betreff_match else None

            # Länge des Sachverhalts in Wörtern
            length_match = re.search(
                length_pattern,
                text,
                flags=re.DOTALL | re.IGNORECASE,
            )
            decision_length = None
            if length_match:
                decision_text = re.sub(
                    r"\s+", " ", length_match.group(1)
                ).strip()
                decision_length = len(decision_text.split())

            # Ausgang: das im Dispositiv zuerst vorkommende relevante Ergebnis.
            dispositive_match = re.search(
                dispositiv_pattern,
                text,
                flags=re.IGNORECASE | re.DOTALL,
            )
            result = None

            if dispositive_match:
                dispositive_text = re.sub(
                    r"\s+", " ", dispositive_match.group(2)
                ).strip()

                result_patterns = [
                    (r"gegenstandslos", "Abschreibung als gegenstandslos"),
                    (
                        r"teilweise gutgeheissen|In teilweiser Gutheissung",
                        "Teilweise Gutheissung",
                    ),
                    (r"gutgeheissen|In Gutheissung", "Gutheissung"),
                    (r"abgewiesen|In Abweisung", "Abweisung"),
                    (r"nicht eingetreten", "Nichteintreten"),
                ]

                matches = []
                for pattern, label in result_patterns:
                    match = re.search(
                        pattern, dispositive_text, flags=re.IGNORECASE
                    )
                    if match:
                        matches.append((match.start(), label))

                if matches:
                    result = min(matches, key=lambda item: item[0])[1]

            # Minderheitsvotum
            dissenting_opinion = ""
            dissent_patterns = [
                r"Abweichende Meinung einer Kammerminderheit",
                r"Abweichende Meinung des Gerichtsschreibers",
                r"Abweichende Meinung der Gerichtsschreiberin",
                r"Abweichende Meinung einer Minderheit",
            ]

            for pattern in dissent_patterns:
                if re.search(pattern, text, flags=re.IGNORECASE):
                    dissenting_opinion = "Ja!"
                    break

            rows.append({
                "Verfahrensnummer": decision_number,
                "Entscheiddatum": decision_date,
                "Abteilung": section,
                "Rechtsgebiet": rechtsgebiet,
                "Betreff": betreff,
                "Ausgang": result,
                "Gewichtung": weight,
                "Länge (Wörter)": decision_length,
                "Richter:innen": ", ".join(judges) if judges else None,
                "Gerichtsschreiber:in": clerk,
                "Minderheitsvotum": dissenting_opinion,
                "LinkURL": link,
            })

        except requests.RequestException as error:
            print(f"HTTP-Fehler beim Abruf von {link}: {error}")
        except Exception as error:
            print(f"Fehler bei der Verarbeitung von {link}: {error}")

    print(
        f"Ergebnis für {pub_date_ddmmyyyy}: "
        f"{len(rows)} von {len(links)} Entscheiden verarbeitet."
    )
    return rows


def build_html(days_data):
    """Build the HTML page from (publication date, rows) tuples."""
    tz = pytz.timezone("Europe/Zurich")
    now = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    parts = []

    parts.append("""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VG Zürich – Veröffentlichte Entscheide (letzte 7 Tage)</title>
<style>
  :root{--bg:#0b0f19;--panel:#111727;--muted:#9aa3b2;--text:#e8ecf1;--accent:#4da3ff;}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Inter,Arial,sans-serif;background:var(--bg);color:var(--text);}
  header{padding:24px 16px;text-align:center;}
  h1{margin:0 0 8px 0;font-size:1.6rem;}
  .sub{color:var(--muted);font-size:.95rem}
  .wrap{max-width:1900px;margin:0 auto;padding:0 16px 56px}
  .day{background:var(--panel);border-radius:16px;padding:16px 16px 8px;margin:16px 0;box-shadow:0 10px 30px rgba(0,0,0,.25);display:block}
  .day h2{margin:4px 0 12px 0;font-size:1.2rem;color:#fff;display:block}
  .toolbar{display:flex;gap:12px;align-items:center;justify-content:space-between;margin:8px 0 12px}
  table{width:100%;border-collapse:collapse;font-size:.95rem}
  th,td{padding:10px 8px;vertical-align:top;border-top:1px solid #1c2740}
  th{position:sticky;top:0;background:#121a2d;text-align:left}
  tr:hover{background:#0f1728}
  .pill{display:inline-block;padding:2px 8px;border-radius:999px;background:#0e233a;color:#b9d8ff;border:1px solid #203a5c;font-size:.85rem}
  a{color:var(--accent);text-decoration:none}
  a:hover{text-decoration:underline}
  .empty{color:var(--muted);padding:8px 0}
  footer{color:var(--muted);text-align:center;padding:24px}
  table td:nth-child(3), table th:nth-child(3) {width:150px;}
  table td:nth-child(9), table th:nth-child(9) {width:300px;}
  table td:nth-child(10), table th:nth-child(10) {width:150px;}
</style>
<script>
function filterTable(dayId){
  const q = document.getElementById('q_'+dayId).value.toLowerCase();
  const rows = document.querySelectorAll('#tbl_'+dayId+' tbody tr');
  rows.forEach(tr=>{
    const text = tr.innerText.toLowerCase();
    tr.style.display = text.indexOf(q) !== -1 ? '' : 'none';
  });
}
function sortTable(tableId, colIndex) {
  const table = document.getElementById(tableId);
  const tbody = table.querySelector("tbody");
  const rows = Array.from(tbody.querySelectorAll("tr"));
  const currentDir = table.getAttribute("data-sort-dir") === "asc" ? "desc" : "asc";
  table.setAttribute("data-sort-dir", currentDir);

  rows.sort((a, b) => {
    const A = a.children[colIndex].innerText.trim();
    const B = b.children[colIndex].innerText.trim();
    const headerText = table.querySelectorAll("th")[colIndex].innerText;

    if (headerText.includes("Entscheiddatum")) {
      const parseDate = str => {
        const [d, m, y] = str.split(".").map(Number);
        return new Date(y, m - 1, d);
      };
      return currentDir === "asc"
        ? parseDate(A) - parseDate(B)
        : parseDate(B) - parseDate(A);
    }

    if (headerText.includes("Abteilung")) {
      const parseAbteilung = str => {
        const num = parseInt(str);
        return isNaN(num) ? 999 : num;
      };
      const valA = parseAbteilung(A);
      const valB = parseAbteilung(B);
      return currentDir === "asc" ? valA - valB : valB - valA;
    }

    const isNumeric = !isNaN(parseFloat(A)) && !isNaN(parseFloat(B));
    if (isNumeric) {
      return currentDir === "asc" ? A - B : B - A;
    }
    return currentDir === "asc"
      ? A.localeCompare(B, 'de')
      : B.localeCompare(A, 'de');
  });

  tbody.innerHTML = "";
  rows.forEach(row => tbody.appendChild(row));
}
</script>
</head>
<body>
<header>
  <h1>Veröffentlichte Entscheide – Verwaltungsgericht Zürich</h1>
  <div class="sub">Letzte 7 Publikationstage • Aktualisiert: """ + now + """</div>
</header>
<div class="wrap">
""")

    # Eine Tabelle pro Publikationstag erstellen.
    for idx, (pub_date, rows) in enumerate(days_data, start=1):
        parts.append(
            f'<section class="day"><h2>Publikationen am '
            f'{html.escape(pub_date)}</h2>'
        )

        if not rows:
            parts.append(
                '<div class="empty">Keine Entscheide publiziert.</div></section>'
            )
            continue

        parts.append(f'<table id="tbl_{idx}"><thead><tr>')
        headers = [
            "Verfahrensnummer",
            "Entscheiddatum",
            "Abteilung",
            "Rechtsgebiet",
            "Betreff",
            "Ausgang",
            "Gewichtung",
            "Länge (Wörter)",
            "Richter:innen",
            "Gerichtsschreiber:in",
            "Minderheitsvotum",
            "Link",
        ]

        for col_index, header in enumerate(headers):
            parts.append(
                f"<th onclick=\"sortTable('tbl_{idx}', {col_index})\" "
                f"style='cursor:pointer'>{html.escape(header)} ▲▼</th>"
            )
        parts.append("</tr></thead><tbody>")

        for row in rows:
            parts.append("<tr>")
            parts.append(
                f"<td>{html.escape(row.get('Verfahrensnummer') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Entscheiddatum') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Abteilung') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Rechtsgebiet') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Betreff') or '')}</td>"
            )
            parts.append(
                f"<td><span class='pill'>"
                f"{html.escape(row.get('Ausgang') or '')}</span></td>"
            )
            parts.append(
                f"<td>{html.escape(str(row.get('Gewichtung') or ''))}</td>"
            )
            parts.append(
                f"<td>{html.escape(str(row.get('Länge (Wörter)') or ''))}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Richter:innen') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Gerichtsschreiber:in') or '')}</td>"
            )
            parts.append(
                f"<td>{html.escape(row.get('Minderheitsvotum') or '')}</td>"
            )

            link = row.get("LinkURL")
            if link:
                safe_link = html.escape(link, quote=True)
                parts.append(
                    f'<td><a href="{safe_link}" target="_blank" '
                    f'rel="noopener noreferrer">Link</a></td>'
                )
            else:
                parts.append("<td></td>")

            parts.append("</tr>")

        parts.append("</tbody></table></section>")

    parts.append("""</div>
<footer>Die vorliegende Website ist ein privates Projekt und wird nicht vom Verwaltungsgericht Zürich geführt.</footer>
</body>
</html>""")

    with open(OUTPUT_HTML, "w", encoding="utf-8") as output_file:
        output_file.write("".join(parts))

    return os.path.abspath(OUTPUT_HTML)


# ------------ Run: scrape last 7 calendar days and build HTML ------------
if __name__ == "__main__":
    days = []

    for day_offset in range(7):
        pub_date = (
            datetime.now(pytz.timezone("Europe/Zurich"))
            - timedelta(days=day_offset)
        ).strftime("%d.%m.%Y")

        try:
            rows = scrape_for_date(pub_date)
            days.append((pub_date, rows))
        except requests.RequestException as error:
            print(f"Fehler bei der Suche für {pub_date}: {error}")
            days.append((pub_date, []))

    output_path = build_html(days)
    print(f"\nHTML erstellt: {output_path}")
