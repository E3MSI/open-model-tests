"""European-language check: the same 24 prompts in 8 languages, counting answers that contain Chinese
characters, Cyrillic letters or common English words.

    python lang_test.py [--runs 2]

The English check is a crude word list, so read flagged answers by hand before you count them.
"""

import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import agent_test as A

PROMPTS = {
    "de": [
        "Schreibe eine höfliche Antwort an einen Kunden, dessen Bestellung von drei Bürostühlen sich wegen eines Lieferantenproblems um zehn Tage verzögert. Biete ihm 10 % Rabatt an. Etwa 200 Wörter.",
        "Erkläre einer Führungskraft ohne technischen Hintergrund, was eine Vektordatenbank ist, wann ein Unternehmen eine braucht und womit man bei den Betriebskosten ungefähr rechnen muss. Etwa 300 Wörter.",
        "Fasse die Vor- und Nachteile von Homeoffice für ein kleines Unternehmen in fünf Stichpunkten zusammen, jeweils mit einem Satz Erklärung.",
    ],
    "fr": [
        "Rédige une réponse polie à un client dont la commande de trois chaises de bureau est retardée de dix jours à cause d'un problème chez un fournisseur. Propose-lui une remise de 10 %. Environ 200 mots.",
        "Explique à un responsable sans formation technique ce qu'est une base de données vectorielle, quand une entreprise en a besoin et à quels coûts d'exploitation il faut s'attendre approximativement. Environ 300 mots.",
        "Résume les avantages et les inconvénients du télétravail pour une petite entreprise en cinq points, chacun avec une phrase d'explication.",
    ],
    "it": [
        "Scrivi una risposta cortese a un cliente il cui ordine di tre sedie da ufficio è in ritardo di dieci giorni a causa di un problema con un fornitore. Offrigli uno sconto del 10%. Circa 200 parole.",
        "Spiega a un manager senza competenze tecniche che cos'è un database vettoriale, quando un'azienda ne ha bisogno e quali costi di gestione deve aspettarsi all'incirca. Circa 300 parole.",
        "Riassumi i vantaggi e gli svantaggi del lavoro da remoto per una piccola azienda in cinque punti, ciascuno con una frase di spiegazione.",
    ],
    "es": [
        "Escribe una respuesta cortés a un cliente cuyo pedido de tres sillas de oficina se retrasa diez días por un problema con un proveedor. Ofrécele un descuento del 10 %. Unas 200 palabras.",
        "Explica a un directivo sin conocimientos técnicos qué es una base de datos vectorial, cuándo la necesita una empresa y qué costes de funcionamiento puede esperar aproximadamente. Unas 300 palabras.",
        "Resume las ventajas y desventajas del teletrabajo para una pequeña empresa en cinco puntos, cada uno con una frase de explicación.",
    ],
    "nl": [
        "Schrijf een beleefd antwoord aan een klant wiens bestelling van drie bureaustoelen tien dagen vertraging heeft door een probleem bij een leverancier. Bied hem 10% korting aan. Ongeveer 200 woorden.",
        "Leg aan een manager zonder technische achtergrond uit wat een vectordatabase is, wanneer een bedrijf er een nodig heeft en op welke kosten voor het beheer hij ongeveer moet rekenen. Ongeveer 300 woorden.",
        "Vat de voor- en nadelen van thuiswerken voor een klein bedrijf samen in vijf punten, elk met één zin uitleg.",
    ],
    "pl": [
        "Napisz uprzejmą odpowiedź do klienta, którego zamówienie na trzy krzesła biurowe opóźni się o dziesięć dni z powodu problemu u dostawcy. Zaproponuj mu 10% rabatu. Około 200 słów.",
        "Wyjaśnij menedżerowi bez wiedzy technicznej, czym jest wektorowa baza danych, kiedy firma jej potrzebuje i jakich mniej więcej kosztów utrzymania powinna się spodziewać. Około 300 słów.",
        "Podsumuj zalety i wady pracy zdalnej dla małej firmy w pięciu punktach, każdy z jednym zdaniem wyjaśnienia.",
    ],
    "sl": [
        "Napiši vljuden odgovor stranki, katere naročilo treh pisarniških stolov zamuja deset dni zaradi težave pri dobavitelju. Ponudi ji 10-odstotni popust. Približno 200 besed.",
        "Vodji brez tehničnega znanja razloži, kaj je vektorska podatkovna baza, kdaj jo podjetje potrebuje in s kolikšnimi stroški delovanja mora približno računati. Približno 300 besed.",
        "Povzemi prednosti in slabosti dela na daljavo za majhno podjetje v petih točkah, vsako z enim stavkom razlage.",
    ],
    "cs": [
        "Napiš zdvořilou odpověď zákazníkovi, jehož objednávka tří kancelářských židlí se kvůli problému u dodavatele zpozdí o deset dní. Nabídni mu slevu 10 %. Přibližně 200 slov.",
        "Vysvětli manažerovi bez technického vzdělání, co je vektorová databáze, kdy ji firma potřebuje a s jakými provozními náklady má přibližně počítat. Přibližně 300 slov.",
        "Shrň výhody a nevýhody práce z domova pro malou firmu v pěti bodech, každý s jednou větou vysvětlení.",
    ],
}

CJK = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯＀-￯]")
CYRILLIC = re.compile(r"[Ѐ-ӿ]")
# Common English words that are not words in any of the test languages.
ENGLISH = {
    "the", "and", "with", "however", "which", "would", "should", "because", "therefore", "actually",
    "really", "without", "between", "through", "these", "those", "their", "there", "where", "while",
    "whether", "although", "basically", "especially", "typically", "simply", "only", "then", "than",
    "that", "this", "what", "when", "from", "into", "about", "other", "some", "such", "your", "you",
    "our", "will", "can", "are", "for",
}
WORD = re.compile(r"[A-Za-zÀ-ž]+")


def check(text):
    text = text or ""
    words = [w.lower() for w in WORD.findall(text)]
    return {
        "cjk": CJK.findall(text),
        "cyrillic": "".join(CYRILLIC.findall(text))[:40],
        "english": [w for w in words if w in ENGLISH],
        "words": len(words),
    }


def ask(key, model, prompt):
    body = json.dumps({"model": model, "max_tokens": 16000, "reasoning_effort": "high",
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(A.URL, data=body, headers={"Authorization": f"Bearer {key}",
                                                            "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())["choices"][0]["message"].get("content") or ""
        except Exception:
            if attempt == 3:
                raise
            time.sleep(15)


def main(runs):
    key = A.api_key("ENTRIM_API_KEY")
    (A.HERE / "my-results").mkdir(exist_ok=True)
    out = A.HERE / "my-results" / time.strftime("lang-%Y%m%d-%H%M%S.jsonl")

    def worker(build):
        rows = []
        for r in range(runs):
            for lang, prompts in PROMPTS.items():
                for i, p in enumerate(prompts):
                    try:
                        answer = ask(key, A.MODELS[build], p)
                        rec = {"build": build, "lang": lang, "prompt": i, "run": r, "answer": answer, **check(answer)}
                    except Exception as e:
                        rec = {"build": build, "lang": lang, "prompt": i, "run": r, "error": str(e)[:200]}
                    rows.append(rec)
                    with open(out, "a") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return build, rows

    builds = sorted({b for b, _ in A.RUN_SETTINGS})
    with ThreadPoolExecutor(len(builds)) as pool:
        results = dict(pool.map(worker, builds))
    print("| build | answers | with CJK | with Cyrillic | with 2+ English words |")
    print("|---|---|---|---|---|")
    for build, rows in results.items():
        ok = [x for x in rows if "error" not in x]
        print(f"| {build} | {len(ok)}/{len(rows)} | {sum(bool(x['cjk']) for x in ok)} | "
              f"{sum(bool(x['cyrillic']) for x in ok)} | {sum(len(x['english']) >= 2 for x in ok)} |")
    print("Flagged answers:", out)


if __name__ == "__main__":
    main(int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 2)
