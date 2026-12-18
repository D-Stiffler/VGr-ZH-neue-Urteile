
    
  
import os
import re
import html
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
import pytz

# -------- Settings --------
BASE_URL = "https://vgrzh.djiktzh.ch"
SEARCH_URL = f"{BASE_URL}/cgi-bin/nph-omniscgi.exe"
OUTPUT_HTML = "index.html"  # saved into the current folder (your PyCharm project)

# -------- Regex patterns (same as your script) --------
judge_block_pattern = r"Mitwirkend:\s*(?:Verwaltungsrichter(?:in)?|Abteilungspräsident(?:in)?|Gerichtspräsident(?:in)?)[\s\S]+?(?=Gerichtsschreiber)"
clerk_pattern = r"Gerichtsschreiber(?:in)?\s+([A-ZÄÖÜ][^.]+)\."
decision_pattern = r"\b[A-Z]{2,3}\.\d{4}\.\d{5}\b"
decision_date_pattern = r"vom\s+(.+?)\s+Spruchkörper"
section_pattern = r"Spruchkörper:\s*(.*?)(?=\s*/|\s*Weiterzug:|$)"
weight_pattern = r"Gewichtung:\s*([1-5])"
rechtsgebiet_pattern = r"Rechtsgebiet:\s*(.+?)\s*Betreff"
betreff_pattern = r", betreffend\s+(.+?),\s+hat sich ergeben"
length_pattern = r"hat sich ergeben:(.+?)(?=Demgemäss erkennt|Demgemäss verfügt|Demgemäss beschliesst|Der Einzelrichter erkennt|Der Einzelrichter verfügt|Die Einzelrichterin erkennt|Die Einzelrichterin verfügt)"
dispositiv_pattern = r"(Demgemäss erkennt|Demgemäss verfügt|Demgemäss beschliesst|Der Einzelrichter erkennt|Der Einzelrichter verfügt|Die Einzelrichterin erkennt|Die Einzelrichterin verfügt)(.+?)(?=Total der Kosten)"

def scrape_for_date(pub_date_ddmmyyyy: str):
    """Scrape one publication date; return a list of dict rows."""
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
