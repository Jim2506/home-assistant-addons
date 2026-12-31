# Essensplaner

Rezepte aus Instagram importieren, im Wochenplaner einplanen und daraus eine Einkaufsliste erstellen. Die Einkaufsliste lässt sich unterwegs über die Home-Assistant-App abhaken; mehrere Handys sehen Änderungen nach wenigen Sekunden.

## Konfiguration

| Option | Beschreibung |
|---|---|
| `anthropic_api_key` | API-Key von Anthropic. Pflicht: ohne ihn lassen sich keine Rezepte importieren. Planer und Einkaufsliste funktionieren auch ohne. |
| `model` | Claude-Modell für den Rezept-Import und das Auslesen von Packungsfotos. Leer (Standard, empfohlen): das Add-on nimmt sein Standardmodell, derzeit `claude-sonnet-5-5`, und wechselt mit Updates auf neuere. Ein Modell, das Anthropic nicht (mehr) kennt, ersetzt das Add-on durch sein Standardmodell und zeigt das unter KI-Nutzung. |
| `model_simple` | Günstigeres Claude-Modell für einfache Aufgaben: Zeiten und Nährwerte, Zutatenwerte, Strichcodes auf Fotos. Standard: `claude-haiku-5-5` (etwa ein Zwanzigstel des Preises). Leer lassen, um dafür auch `model` zu nehmen. |
| `claude_daily_limit` | Höchstens so viele Anfragen an Claude pro Person und Tag (Rezept importieren, Zeiten und Nährwerte ermitteln, Zutaten aufräumen, Packung oder Strichcode lesen; dazu das Einsortieren neuer Zutaten beim Speichern eines Rezepts). Das Aufräumen aller älteren Rezepte zählt als eine Anfrage. Standard: 50, 0 = keine Grenze. Unabhängig davon sind es höchstens 10 pro Minute. Über das Handy geteilte Links zählen zusammen als eine Person, ebenso das Einsortieren von Hand hinzugefügter Artikel der Einkaufsliste. Ist die Grenze erreicht, landen neue Zutaten unter „Sonstiges“. |
| `instagram_sessionid` | Optional. Instagram-Login für den Import, siehe [Instagram-Login](#instagram-login). |
| `instagram_cookies` | Optional. Alternative zur Session-ID: Pfad zu einer `cookies.txt` (Netscape-Format) eines Browsers, in dem Instagram eingeloggt ist, z. B. `/share/instagram_cookies.txt`. Ohne Eintrag wird `instagram_cookies.txt` im Konfigurationsordner des Add-ons genommen, wenn es dort liegt (in Home Assistant `/addon_configs/…_meal_planner/`, z. B. über das Samba- oder File-Editor-Add-on). Ist eine Session-ID eingetragen, hat sie Vorrang. |
| `log_level` | Wie ausführlich das Protokoll des Add-ons ist: `debug`, `info`, `warning` oder `error`. Standard: `info`. Jede einzelne Anfrage steht erst bei `debug` im Protokoll. |
| `todo_entity` | Optional. To-do-Liste in Home Assistant, mit der die Einkaufsliste abgeglichen wird, z. B. `todo.einkaufsliste` (siehe [Einkaufsliste in Home Assistant](#einkaufsliste-in-home-assistant)). |
| `update_ytdlp` | Hält das Werkzeug für den Instagram-Abruf (yt-dlp) aktuell: beim Start und einmal am Tag. Instagram ändert sich oft, ohne Aktualisierung schlagen Importe sonst bis zur nächsten Add-on-Version fehl. Standard: an. Übernommen werden nur Versionen, die seit mindestens drei Tagen veröffentlicht sind: Eine fehlerhafte Version ist bis dahin meist zurückgezogen. Wer lieber bei der Version des Add-ons bleibt, schaltet die Option aus; Instagram-Importe können dann zwischen zwei Add-on-Versionen ausfallen. Das Ergebnis steht im Protokoll des Add-ons. |
| `plan_sensors` | Zeigt die Gerichte von heute und morgen als Sensoren in Home Assistant (siehe [Plan in Home Assistant](#plan-in-home-assistant)). Standard: an. |

## Rezept importieren

1. Reiter **Sammlungen** → der runde **+**-Knopf unten rechts (**Rezept hinzufügen**)
2. Link einfügen, Sammlung wählen, **Importieren**. Das kann ein Instagram-Beitrag oder eine Rezeptseite sein (z. B. Chefkoch oder ein Foodblog). Rezepte von englischsprachigen Seiten werden ins Deutsche übersetzt.
3. Der Dialog schließt sich sofort, der Import läuft im Hintergrund weiter (meist unter einer Minute). Oben in den Sammlungen steht so lange „Ein Rezept wird importiert …“; du kannst währenddessen weitermachen. Ist das Rezept fertig, erscheint unten „„…“ importiert.“ mit **Ansehen**.
4. Klappt der Link nicht (z. B. weil Instagram oder die Seite blockiert), meldet der Hinweis den Grund; technische Einzelheiten stehen im Protokoll des Add-ons. **Nochmal** öffnet den Dialog mit dem Link: Beschreibungstext bzw. Rezept von der Seite kopieren und in das Textfeld einfügen. Der eingefügte Text hat dann Vorrang; der Link wird nur noch als Quelle gespeichert.

**Aus einem Kochbuch oder Screenshot:** Statt eines Links **Foto oder Screenshot** antippen und bis zu vier Bilder wählen (z. B. beide Seiten eines Rezepts) oder ein Foto aufnehmen, dann **Importieren**. Das Rezept wird von den Bildern abgelesen; ein zusätzlich eingefügter Text hilft bei schwer lesbaren Stellen.

Ist ein Link schon gespeichert, fragt der Essensplaner nach („Dieser Link ist schon als „…“ gespeichert.“), statt das Rezept doppelt anzulegen. Sieht ein neues Rezept aus wie ein gespeichertes (gleicher Titel oder fast dieselben Zutaten, z. B. dasselbe Rezept aus einem Reel und von einem Blog), wird es gespeichert, und der Hinweis sagt „Ähnlich wie „…“, vielleicht doppelt.“ Erkennt der Import nur ein oder zwei Zutaten oder leitet die Seite auf eine andere Adresse weiter, wird das Rezept trotzdem gespeichert und der Hinweis sagt, was du prüfen solltest.

### Direkt aus Instagram teilen

Mit der Home-Assistant-App auf dem Handy geht es auch ohne den Essensplaner zu öffnen:

1. In Instagram (oder im Browser, in der Chefkoch-App …) auf **Teilen** tippen.
2. **Home Assistant** als Ziel wählen (eventuell unter „Mehr“), auf dem iPhone mit **Senden** bestätigen.
3. Der Essensplaner importiert das Rezept nach „Unsortiert“. Nach etwa einer Minute erscheint in Home Assistant eine Benachrichtigung (Glocke in der Seitenleiste): „Rezept „…“ importiert“ oder der Grund, warum es nicht geklappt hat.

Geteilt werden kann alles mit einem Link. Teilst du etwas ohne Link an Home Assistant, ignoriert der Essensplaner es. Läuft der Import noch, zeigt auch der Essensplaner oben in den Sammlungen „Ein Rezept wird importiert …“. Ist das Add-on gerade gestoppt, geht das Geteilte verloren; startet es während des Imports neu, meldet es das. Dann einfach nochmal teilen.

Beim Import werden Zutatennamen vereinheitlicht: Gibt es eine Zutat schon in einem anderen Rezept, wird derselbe Name verwendet (z. B. „Knoblauch“ statt „Knoblauchzehen“). Sorten wie „light“, „fettarm“ oder „Bio“ stehen als Hinweis an der Zutat, nicht im Namen, damit sie auf der Einkaufsliste zusammengefasst werden. Zubereitungshinweise wie „gewürfelt“ oder „zimmerwarm“ stehen nur im Rezept, nicht auf der Einkaufsliste.

Rezepte, deren Zutaten nur in den Kommentaren stehen („Kommentiere REZEPT“), können nicht importiert werden.

## Instagram-Login

Meist klappt der Import ohne Login. Blockiert Instagram Abrufe ohne Login, meldet der Import „Instagram verlangt einen Login“. Dann hilft die Session-ID eines eingeloggten Browsers:

1. Am Computer instagram.com öffnen und einloggen, am besten mit einem Zweitkonto statt dem eigenen.
2. Entwicklertools öffnen (F12) → **Application** (Chrome/Edge) bzw. **Web-Speicher** (Firefox) → **Cookies** → `https://www.instagram.com`.
3. Den Wert von `sessionid` kopieren und in der Add-on-Konfiguration bei **Instagram-Session-ID** einfügen, speichern, Add-on neu starten.
4. Im Browser danach **nicht abmelden**, nur den Tab schließen: Abmelden macht die Session-ID ungültig.

Benutzername und Passwort werden bewusst nicht abgefragt: Instagram reagiert auf Logins von einem Server oft mit Sicherheitsabfragen oder sperrt das Konto.

Die Session-ID gilt meist viele Monate. Sie verfällt, wenn du dich in diesem Browser bei Instagram abmeldest, das Passwort änderst oder Instagram die Sitzung beendet. Dann meldet der Import „Instagram-Login abgelaufen“: Session-ID wie oben neu kopieren. Bis dahin kannst du jederzeit den Beschreibungstext einfügen.

## Sammlungen

Die App startet im Reiter **Sammlungen**. Er zeigt alle Sammlungen als Kacheln mit Vorschaubildern und Anzahl der Rezepte; **Alle Rezepte** zeigt alles auf einmal.

- **Neue Sammlung:** Kachel **Sammlung erstellen**, oder beim Import bzw. im Rezept unter **Sammlung** den Eintrag **+ Neue Sammlung …** wählen und einen Namen eingeben. Gibt es den Namen schon (Groß- und Kleinschreibung egal), landet das Rezept in der bestehenden Sammlung.
- **Sammlung wählen:** Beim Import ist die gerade geöffnete Sammlung vorausgewählt; die Liste zeigt alle Sammlungen.
- **Umbenennen oder löschen:** Sammlung öffnen → **⋮** (oben rechts). Beim Löschen wandern die Rezepte nach „Unsortiert“, außer sie sind auch in einer anderen Sammlung; „Unsortiert“ selbst bleibt immer bestehen.
- **Haushalt:** Sammlungen → **⋮** → **Haushalt** → **Personen im Haushalt**, z. B. 3: so viele essen pro Mahlzeit mit. Eingeplant und eingekauft wird, was das Rezept ergibt (ein Rezept für 4 bleibt bei 4 Portionen). Beim Einplanen steht dann, ob es reicht („3 essen mit · 1 Portion bleibt übrig“ oder „Reicht für 2 von 3“), **Meal Prep** teilt die Reste danach auf, und der Planer zeigt, wo Portionen fehlen.
- **Portionen umrechnen:** Im Rezept mit **−** und **+** neben den Portionen; die Mengen werden sofort umgerechnet. **Einplanen** und **Einkaufsliste** übernehmen die angezeigten Portionen, das Rezept selbst bleibt unverändert.
- **Einplanen:** Rezept öffnen → **Einplanen**, einen oder mehrere Tage (heute bis in zwei Wochen) antippen und die Portionen wählen (vorausgefüllt mit denen im Rezept). **Zum Planer** springt danach in die passende Woche. Mehr zu mehreren Tagen und Meal Prep unter [Planer](#planer).
- **Kochmodus:** Rezept öffnen → **Kochmodus** neben „Zubereitung“. Zeigt einen Schritt nach dem anderen in großer Schrift, mit **Weiter** und **Zurück**; die Zutaten lassen sich aufklappen. Solange der Kochmodus offen ist, bleibt der Bildschirm an, auch wenn Home Assistant ohne https geöffnet ist. Steht in einem Schritt eine Zeit („20 Minuten köcheln“), startet **Timer 20 Min.** einen Timer; bei „10–15 Minuten“ gibt es beide Zeiten zur Wahl. Der laufende Timer steht unter dem Schritt: mit **−1 Min.**, **+1 Min.** und **+5 Min.** verkürzen oder verlängern, mit ✕ beenden. Er läuft weiter, wenn du zum nächsten Schritt gehst, und klingelt bzw. vibriert am Ende. Aufgeklappte Zutaten bleiben beim Blättern offen. Schließt du den Kochmodus oder lädt die App neu, läuft der Timer weiter und steht oben über der Seite. Ist er abgelaufen, während der Essensplaner geschlossen war, klingelt er beim nächsten Öffnen. Auch ein Neustart des Add-ons (z. B. ein Update) hält ihn nicht an. Ein Timer läuft auf allen Geräten, auf denen der Essensplaner offen ist: auf dem Handy gestartet, steht er nach wenigen Sekunden auch auf dem Tablet in der Küche, klingelt dort und lässt sich dort ändern oder beenden. Damit ein Timer auch bei geschlossener App oder gesperrtem Bildschirm klingelt, gibt es die Vorlage **Timer abgelaufen** (siehe [Fertige Automationen](#fertige-automationen)). Wischen nach links oder rechts blättert ebenfalls zum nächsten oder vorigen Schritt.
- **Zeiten und Nährwerte:** Im Rezept stehen Arbeitszeit und Gesamtzeit sowie kcal, Eiweiß, Kohlenhydrate und Fett pro Portion. Beim Import kommen sie aus dem Rezept, wenn es sie nennt (viele Rezeptseiten tun das); sonst schätzt sie das Modell, dann steht „geschätzt“ dabei. Die Gesamtzeit steht auch auf der Rezeptkarte. Korrigieren lassen sie sich im Editor unter **Zeiten und Nährwerte**.
  - Für ältere Rezepte: im Rezept **Zeiten und Nährwerte ermitteln** antippen, oder in den Sammlungen unter **⋮** (oben rechts) beim Hinweis „… ohne vollständige Zeiten, Nährwerte oder Saison“ **Ermitteln** für alle auf einmal (läuft im Hintergrund; jedes Rezept ist eine Anfrage an Claude mit dem API-Key des Add-ons). **Jetzt** ermittelt sie sofort, eins nach dem anderen; **Im Batch** kostet die Hälfte, die Ergebnisse kommen meist nach einigen Minuten, spätestens nach 24 Stunden, und die App muss dafür nicht offen sein; was dabei herauskam, zeigt jedes Handy beim nächsten Öffnen einmal unten an. Der Pfeil-Knopf neben den Werten ermittelt sie neu.
  - **Aus den Zutaten berechnet:** Die Nährwerte werden aus den Zutaten zusammengerechnet: mit deinen eigenen Produkten, wo eins verknüpft ist, sonst mit allgemeinen Werten („geschätzt“). Unter den Werten steht, worauf sie beruhen, z. B. „1 mit eigenem Produkt, 3 geschätzt, ohne Safran“. Nennt die Rezeptquelle eigene Nährwerte, bleiben diese stehen, bis du ein Produkt verknüpfst.
- **Produkte:** Sammlungen → **⋮** → **Produkte und Nährwerte** → **Produkt scannen**. Den Strichcode vor die Kamera halten, ein Foto davon machen oder die Nummer darunter eintippen. Name, Bild und Nährwerte pro 100 g kommen von Open Food Facts; bitte mit der Packung vergleichen und speichern. Kennt Open Food Facts das Produkt nicht (oder hat es keinen Strichcode), Vorderseite und Nährwerttabelle fotografieren: Name und Werte werden ausgelesen. Alles lässt sich auch von Hand eingeben.
  - **Mit Zutaten verknüpfen:** Nach dem Speichern fragt die App „Für welche Zutaten?“, z. B. Frischkäse light für „Frischkäse“. Oder im Rezept eine Zutat antippen → **Produkt scannen**, ein eigenes Produkt wählen oder die Verknüpfung **Lösen**. Die Verknüpfung gilt in allen Rezepten mit dieser Zutat; das Produkt steht dann unter der Zutat.
  - **Zutaten ohne Produkt:** Oben auf der Seite **Produkte und Nährwerte** stehen die Zutaten deiner Rezepte, die noch kein Produkt haben, die aus den meisten Rezepten zuerst. Antippen bietet **Produkt scannen**, ein Produkt zum Auswählen oder **Kein Produkt nötig** (für Salz, Wasser, Gewürze: die Zutat rechnet weiter mit allgemeinen Werten und verschwindet aus der Liste; **Doch ein Produkt** nimmt das zurück).
  - Für Stück-, Dosen- oder Packungsangaben („1 Packung Frischkäse“) rechnet die App mit dem Packungs- bzw. Stückgewicht des Produkts; das lässt sich im Produkt eintragen.
  - Damit die Kamera live scannen kann, braucht die Companion-App die Kamera-Berechtigung, und Home Assistant muss über **https** geöffnet sein (zu Hause nimmt die App oft die http-Adresse; dann sagt der Scanner das). Ohne beides funktionieren Foto und Eintippen.
- **Notizen:** Rezept öffnen → **Notiz hinzufügen**, z. B. „Beim nächsten Mal weniger Salz“. Die Notiz steht oben im Rezept und im Kochmodus; antippen ändert sie.
- **Schlagwörter:** Im Editor unter **Schlagwörter** die passenden antippen (dort stehen alle, die deine Rezepte schon haben) oder ein neues eintippen und mit Enter hinzufügen. Passende schlägt der Editor gestrichelt vor; erst Antippen übernimmt sie:
  - „vegetarisch“: nichts aus „Fleisch & Fisch“; „vegan“: auch nichts aus „Milch, Käse & Eier“ und kein Honig.
  - „schnell“: höchstens 30 Minuten.
  - „eiweißreich“: mindestens ein Viertel der kcal aus Eiweiß, oder 30 g pro Portion bei mindestens einem Fünftel; „leicht“: höchstens 500 kcal pro Portion.
  - „ofen“ und „airfryer“: die Zubereitung nennt Backofen, Umluft oder Grad bzw. Airfryer oder Heißluftfritteuse. Ein Rezept kann beliebig viele Schlagwörter haben. In einer Sammlung filtern die Schlagwort-Chips oben; die Suche findet Schlagwörter auch.
- **Rezept verschieben:** Rezept öffnen → Stift (**Bearbeiten**) → unter **Sammlungen** die alte abwählen und die neue antippen, oder eine neue Sammlung eintippen.
- **In mehreren Sammlungen:** Im Editor unter **Sammlungen** mehrere antippen, z. B. „Abends“ und „Meal Prep“. Das Rezept steht dann in jeder davon. Wird eine Sammlung gelöscht, bleiben ihre Rezepte in ihren anderen Sammlungen; nur Rezepte, die in keiner anderen sind, kommen nach „Unsortiert“.
- **Rezept löschen:** Rezept öffnen → Stift (**Bearbeiten**) → **Löschen** (unten, neben **Speichern**). Es verschwindet auch aus Planer und Einkaufsliste.
- **Sortieren und filtern:** In einer Sammlung oben nach **Neueste zuerst**, **A–Z**, **Beste zuerst**, **Zuletzt gekocht** oder **Lange nicht gekocht** sortieren; **Ab 4 Sternen** zeigt nur die Lieblingsrezepte. „Gekocht“ heißt: an einem vergangenen Tag im Planer eingeplant. Die Auswahl bleibt auf dem Gerät gespeichert.
- **Bewerten:** Rezept öffnen (aus den Sammlungen oder dem Planer) und 1 bis 5 Sterne antippen; nochmal auf denselben Stern tippen entfernt die Bewertung. Die Sterne stehen dann auch auf der Rezeptkarte.
- **Saison:** Beim Import nennt Claude die Jahreszeiten, in die ein Gericht passt, z. B. Kürbissuppe: Herbst, Winter. Das Rezept zeigt sie, außer es passt das ganze Jahr. **Was kochen wir?**, **Woche füllen** und **Anderes Rezept** schlagen es außerhalb seiner Saison nicht vor (Frühling März bis Mai, Sommer Juni bis August, Herbst September bis November, Winter Dezember bis Februar). Im Editor unter **Saison** lässt es sich ändern; keine angetippt heißt das ganze Jahr. Ältere Rezepte bekommen ihre Saison mit dem Ermitteln der Zeiten und Nährwerte (siehe oben); bis dahin gelten sie als ganzjährig.
- **Suche:** Das Suchfeld oben durchsucht alle Rezepte nach Titel, Schlagwörtern und Zutaten, z. B. „Linsen“ oder „Hähnchen“.
- **Doppelte Rezepte:** Haben zwei Rezepte denselben Titel oder fast dieselben Zutaten (Gewürze und Öle zählen nicht), steht unter **⋮** in den Sammlungen „Ein Rezept ist vielleicht doppelt“ (ein Punkt auf **⋮** zeigt neue Hinweise). **Ansehen** zeigt die Paare; ein Rezept antippen öffnet es, löschen lässt es sich dort unter **Bearbeiten**. **Kein Duplikat** nimmt ein Paar dauerhaft aus der Liste.

## Zutaten und Vorrat

Reiter **Sammlungen** → **⋮** → **Zutaten und Vorrat**.

**Habe ich immer da** listet deine Vorräte (z. B. Salz, Öl, Pfeffer). Sie kommen nicht von selbst auf die Einkaufsliste, siehe [Einkaufsliste](#einkaufsliste). ✕ entfernt eine Zutat wieder aus dem Vorrat.

### Zutaten zusammenführen

Verschiedene Namen für dieselbe Zutat (z. B. „Knoblauch“ und „Knoblauchzehen“) landen auf der Einkaufsliste in getrennten Zeilen. So führst du sie zusammen:

1. Reiter **Sammlungen** → **⋮** → **Zutaten und Vorrat**. Die Liste zeigt alle Zutaten aus allen Rezepten alphabetisch, mit der Anzahl der Rezepte.
2. Die gleichen Zutaten anhaken (das Filterfeld hilft, z. B. „zwiebel“).
3. **N zusammenführen** → neuen Namen wählen (vorausgewählt ist der häufigste) oder **Anderer Name …** → **Zusammenführen**.

Oben stehen **Vorschläge** für Namen, die wahrscheinlich dieselbe Zutat meinen (z. B. „Zwiebel“ und „Zwiebeln“, „Knoblauch“ und „Knoblauchzehen“, „Möhre“ und „Karotte“). **Zusammenführen** öffnet direkt den Dialog dazu, ✕ blendet einen unpassenden Vorschlag auf diesem Gerät aus.

Ist nur eine Zutat angehakt, wird sie umbenannt. Die Änderung gilt für alle Rezepte und die Einkaufsliste und lässt sich nicht rückgängig machen. Varianten wie „Schmelzkäse light“ → „Schmelzkäse“ bleiben als Hinweis („light“) an der Zutat erhalten.

### Ältere Rezepte aufräumen

Rezepte, die vor den heutigen Import-Regeln gespeichert wurden, haben oft noch Namen wie „Knoblauchzehen“, „Schmelzkäse light“ oder „Zwiebel, gewürfelt“. Claude bringt ihre Zutaten auf den heutigen Stand: derselbe Name für dieselbe Zutat, Sorte und Zubereitung getrennt, passende Kategorie. Mengen, Schritte und Titel bleiben, wie sie sind; verknüpfte Produkte, „Habe ich immer da“ und für ein Gericht abgewählte Zutaten gehen mit dem neuen Namen mit.

- **Ein Rezept:** Rezept öffnen → Stift (**Bearbeiten**) → **Aufräumen** unter den Zutaten. Die Zutaten werden im Editor ersetzt; erst **Speichern** übernimmt sie, vorher kannst du jede Zeile prüfen. Du kannst währenddessen weiterschreiben: eine Zutat, die du inzwischen änderst, bleibt so.
- **Alle älteren Rezepte:** Reiter **Sammlungen** → **⋮** → **Zutaten und Vorrat** → **Ältere Rezepte aufräumen** → **Aufräumen**. Das läuft im Hintergrund (eine Anfrage an Claude pro Rezept, mit dem günstigeren Modell; **Im Batch** zum halben Preis, mit Ergebnissen meist nach einigen Minuten) und speichert direkt; vorher legt das Add-on eine Kopie der Datenbank an (`meal_planner.db.before-tidy.bak`). Von Hand eingegebene und neu importierte Rezepte sind schon aufgeräumt.

## Rezept selbst eingeben oder korrigieren

- **Neu:** im Dialog **Rezept hinzufügen** (runder **+**-Knopf) auf **Manuell eingeben** tippen.
- **Foto:** Rezept öffnen → Stift (**Bearbeiten**) → **Foto** (Kamera oder Galerie) und **Speichern**. Ersetzt auch das importierte Bild; **Entfernen** löscht es.
- **Korrigieren:** Rezept öffnen → Stift (**Bearbeiten**). Nennt ein importiertes Rezept keine Portionen, nimmt der Essensplaner 2 an und zeigt **Portionen geschätzt**, bis das Rezept einmal im Editor gespeichert wurde. So lassen sich auch Fehler beim Import beheben, z. B. falsche Mengen, Einheiten, Kategorien oder Portionen.

Je Zutat gibt es Name, Menge und Einheit; unter **Sorte, Zubereitung, Kategorie** eine optionale **Sorte** (zählt beim Einkauf und steht auf der Einkaufsliste, z. B. „light“ oder „Bio“), eine optionale **Zubereitung** (steht nur im Rezept, z. B. „gewürfelt“) und die Kategorie. Die Kategorie musst du nicht wählen: Kennt der Essensplaner die Zutat aus einem anderen Rezept, steht ihre Kategorie gleich darunter; neue Zutaten bekommen ihre beim **Speichern** (alle zusammen eine Anfrage an Claude; ohne API-Key „Sonstiges“). **Scannen** fügt eine Zutat per Strichcode hinzu und verknüpft das Produkt mit ihr, damit seine Nährwerte zählen. Mengen dürfen mit Komma oder als Bruch eingegeben werden (`1,5` oder `1/2`). Die Zubereitung steht in einem Textfeld, ein Schritt pro Zeile. Ist ein bearbeitetes Rezept auf der Einkaufsliste, wird die Liste automatisch angepasst.

Für längere Rezepte geht es oft schneller, den Text in das Textfeld beim Import einzufügen und mit **Importieren** auslesen zu lassen.

## Planer

- **Woche:** Oben steht „Diese Woche“, „Nächste Woche“ … mit den Tagen darunter. Die Pfeile blättern eine Woche weiter, ein Tipp auf die Woche öffnet den Kalender, **Zu dieser Woche** springt zurück. Das Tagebuch des Ernährungstagebuchs blättert seine Tage genauso.
- **+** an einem Tag plant ein Rezept ein. Weitere Tage lassen sich gleich mit antippen: das Rezept steht dann an jedem dieser Tage im Plan und wird für jeden Tag eingekauft.
- **Ohne Rezept:** Beim **+** oben **Ohne Rezept** wählen und eintragen, was es gibt, z. B. „Essen bei Oma“ oder „Pizza bestellen“. Der Eintrag erinnert nur daran, dass der Tag verplant ist: ohne Portionen, ohne Einkauf, ohne Nährwerte. Über **⋮** lassen sich Text, Tag und Mahlzeit ändern.
- **Liegt im Tiefkühler:** Über **⋮** an einem Gericht die Zutaten antippen, die diesmal eingefroren zu Hause sind, z. B. Hackfleisch. Sie werden für dieses Gericht nicht eingekauft, stehen mit Schneeflocke auf der Karte, und die Auftau-Erinnerung (siehe unten) nennt sie am Vorabend. Das gilt nur für diesen Planeintrag, nicht für das Rezept. Wird die Zutat im Rezept umbenannt, bleibt die Markierung (ebenso, was für das Rezept auf der Einkaufsliste abgewählt ist).
- **Meal Prep:** Sind mehrere Tage gewählt, einmal kochen und an den anderen Tagen die Reste essen: **Meal Prep** ankreuzen. Gekocht werden die eingetragenen Portionen. Jeden Tag isst der Haushalt davon, die nächsten Tage bekommen, was übrig bleibt. Ein Beispiel: 4 Portionen für 3 Personen an zwei Tagen ergibt „Pro Tag: Mo 3 · Di 1 · es fehlen 2 Portionen“; **Für alle Tage: 6 kochen** trägt 6 ein. Ohne Haushalt werden die Portionen gleichmäßig verteilt. Bleibt für einen Tag nichts übrig, lässt es sich so nicht einplanen. Am ersten Tag steht das Rezept mit allen gekochten Portionen („Meal Prep“), an den anderen Tagen „Reste vom …“. Eingekauft wird nur für den Kochtag. Ein Reste-Tag lässt sich nicht vor seinen Kochtag verschieben, der Kochtag nicht hinter seine Reste-Tage.
- **Reste einplanen:** Reicht ein Gericht doch noch für einen weiteren Tag, am Gericht **⋮** → **Reste einplanen**, den Tag antippen und **Einplanen**. Der Tag zeigt dann „Reste vom …“, eingekauft wird dafür nichts, und am Kochtag bleiben die Portionen, wie sie sind. Das geht auch an einem Reste-Tag, aber nicht bei einem Eintrag ohne Rezept.
- **Portionen fehlen:** Hat eine Mahlzeit weniger Portionen, als der Haushalt isst, steht am Gericht z. B. „2 Portionen fehlen“ (ab heute; ein Eintrag ohne Rezept zählt als genug, und was heute gekocht wird, zählt ganz, auch wenn Reste davon eingeplant sind). Antippen bietet **2 mehr kochen** am Kochtag (steht er auf der Einkaufsliste, wird mehr eingekauft) oder **Etwas dazu einplanen** für denselben Tag und dieselbe Mahlzeit.
- **Mahlzeit:** Beim Einplanen oder über **⋮** lässt sich **Frühstück**, **Mittag** oder **Abend** wählen. Ein Tag zeigt die Gerichte in dieser Reihenfolge, Gerichte ohne Mahlzeit („Egal“) danach.
- **kcal pro Tag:** Neben jedem Tag steht, was geplant ist, für eine Person: je eine Portion jeder Mahlzeit, z. B. „ca. 1.850 kcal“. Hat eine Mahlzeit keine Nährwerte (ein Eintrag ohne Rezept, ein Rezept ohne Werte), steht „mind. …“ davor.
- **⋮** an einem Gericht: verschieben (den neuen Tag antippen, dann **Speichern**; für einen Tag, der nicht dabei ist, das Datum daneben antippen), Portionen oder Mahlzeit ändern, **Reste einplanen** oder **Entfernen**; **Rückgängig** im Hinweis unten holt ein entferntes Gericht zurück.
- **Was kochen wir?** schlägt gut bewertete Rezepte vor, die länger nicht dran waren (nicht in dieser Woche geplant und nicht in den letzten zwei Wochen gekocht). Rezepte außerhalb ihrer Saison fehlen. Antippen plant das Rezept ein. **Andere Vorschläge** zeigt die nächsten; die Schlagwort-Chips beschränken die Vorschläge z. B. auf „schnell“.
- **Was ist da?** oben in **Was kochen wir?**: eintragen, was im Kühlschrank liegt, mit Komma getrennt, z. B. „Zucchini, Feta, Reis“. Es erscheinen die Rezepte, die das meiste davon verwenden, mit dem, was sonst noch fehlt. Einzahl und Mehrzahl, gängige andere Namen (Möhre, Karotte) und zusammengesetzte Wörter zählen mit: „Tomaten“ findet auch „Kirschtomaten“. Gewürze, Öle und Soßen und der Vorrat („Habe ich immer da“) zählen als da. **Alle Vorschläge** führt zurück.
- **Woche füllen** plant an jedem freien Tag der angezeigten Woche ab heute einen Vorschlag ein, wie bei **Was kochen wir?** und nur in seiner Saison. Dabei wiederholt sich die Hauptzutat nicht: nicht zweimal Nudeln, zweimal Hähnchen oder zweimal Kartoffeln in einer Woche. Findet sich nichts Passendes, bleibt der Tag leer. **Rückgängig** im Hinweis nimmt alle wieder heraus.

  Ist eine Haushaltsgröße eingetragen (Sammlungen → **⋮** → **Haushalt**), plant es nach Portionen: Was ein Rezept mehr ergibt, als der Haushalt isst, kommt als **Reste-Tag** an einem der nächsten freien Tage dran, statt dass dort neu gekocht wird. Ein Beispiel für 3 Personen und Rezepte für 4: Mo, Di und Mi wird gekocht, am Do gibt es je eine Portion Reste von Mo, Di und Mi („Reste vom …“), ab Fr wird wieder gekocht. Reste werden höchstens 3 Tage nach dem Kochen eingeplant, und es zählen nur die Gerichte, die **Woche füllen** selbst einplant. Eingekauft wird nur für die Kochtage. Ohne Haushaltsgröße plant jeder Tag ein ganzes Rezept.

  Vorher fragt es:
  - **Aus den Sammlungen:** nur Rezepte aus den angetippten Sammlungen (auch solche, die dort nur „auch“ drin sind); keine angetippt heißt alle. **Anderes Rezept** bleibt dann auch bei diesen Sammlungen.
  - **Mahlzeit:** z. B. **Mittag**. Dann ist ein Tag frei, solange er kein Mittagessen hat und keinen Eintrag ohne Mahlzeit; ein geplantes Abendessen stört nicht. Bei **Egal** ist nur ein Tag ganz ohne Eintrag frei.
  - **Portionen:** leer lassen nimmt die Portionen aus dem Rezept; eine Zahl gilt für alle eingeplanten Gerichte, und die Einkaufsliste rechnet die Mengen darauf um. Die Haushaltsgröße hier eintragen plant genau für den Haushalt, ohne Reste-Tage.

  Sammlungen und Mahlzeit bleiben für das nächste Mal gespeichert, auch auf den anderen Handys.
- **Anderes Rezept** über **⋮** an einem Gericht tauscht es gegen den nächsten Vorschlag, ebenfalls ohne doppelte Hauptzutat; nochmal tippen zeigt den nächsten. Portionen und Tag bleiben, Reste-Tage und die Einkaufsliste wechseln mit.
- **Vorwoche übernehmen** erscheint in einer leeren Woche und kopiert alle Gerichte der Woche davor (mit **Rückgängig**).

## Einkaufsliste

- **Einkaufsliste** an einem Gericht im Planer bzw. in einem Rezept aus den **Sammlungen** öffnet zuerst **Was brauchst du?**: alle Zutaten mit Mengen. Was du noch da hast, abwählen; nur die angehakten Zutaten kommen auf die Liste. **Auf der Liste** am Gericht nimmt es wieder herunter.
- **Habe ich immer da** (Kühlschrank-Symbol in diesem Dialog) merkt sich eine Zutat als Vorrat, z. B. Salz oder Öl: Sie ist künftig von selbst abgewählt. Die Liste zeigt dann „Vorrat prüfen: Salz, Öl“, damit eine fast leere Flasche auffällt.
- **Woche auf die Einkaufsliste** fügt alle Gerichte der angezeigten Woche hinzu, in der aktuellen Woche ab heute; Vorräte und Reste-Tage bleiben weg.
- **Für N Rezepte** oben in der Liste zeigt, welche Rezepte enthalten sind. Antippen des Rezepts („Zutaten auswählen“) ändert nachträglich, welche Zutaten weggelassen werden. Mit **−** und **+** ändert man die Portionen, für die eingekauft wird (der Planer behält seine Portionen); mit ✕ wird ein Rezept wieder entfernt.
- Sorten aus den Rezepten stehen klein unter dem Artikel, z. B. „light“ unter Schmelzkäse.
- Ist eine Zutat mit einem Produkt verknüpft (siehe **Produkte**), steht das Produkt darunter, z. B. „Exquisa Frischkäse light“: So weiß jeder, welches gemeint ist. In der geteilten Liste steht es hinter der Menge.
- Was du oft von Hand hinzufügst (z. B. Klopapier), steht unten als Vorschlag; antippen setzt es auf die Liste.
- **Von Hand hinzugefügte Artikel** kommen gleich in die richtige Kategorie, wenn der Essensplaner den Namen kennt (aus den Rezepten oder von früher). Neue stehen erst unter **Noch nicht einsortiert**: Sobald zwei Minuten lang nichts dazukam (spätestens nach zehn Minuten), werden alle zusammen mit einer Anfrage an Claude einsortiert. Wer die Liste zu Hause schreibt, hat sie im Laden sortiert. Was einmal einsortiert ist, merkt sich der Essensplaner. Ohne API-Key landen neue Artikel unter „Sonstiges“.
- **Artikel ändern:** die Menge rechts antippen (bei Artikeln ohne Menge den Stift). Menge, Einheit und Kategorie lassen sich ändern. Die Kategorie gilt für diesen Namen überall, auch in den Rezepten, damit er beim nächsten Mal gleich richtig steht. Eine neue Menge ersetzt die aus den Rezepten; braucht später ein weiteres Rezept mehr davon, steht die Zutat wieder mit der Rezeptmenge da.
- **Liste teilen** (Symbol oben) schickt, was noch zu kaufen ist, als Text nach Kategorien (mit den verknüpften Produkten), z. B. per WhatsApp an jemanden ohne Home Assistant. Wo der Browser nicht teilen kann, wird die Liste kopiert und lässt sich in eine Nachricht einfügen.
- Die Liste ist grob wie ein Supermarkt sortiert: Obst und Gemüse zuerst, dann Brot, Trockenes und Konserven, Gewürze, Getränke, und am Ende Fleisch, Kühlregal und Tiefkühl.

Mengen werden auf die Portionen umgerechnet und gleiche Zutaten zusammengefasst. Dieselbe Zutat in verschiedenen Einheiten steht in einer Zeile; Löffel werden dabei wenn möglich umgerechnet (Milch 100 ml + 2 EL = 130 ml, Butter 50 g + 2 EL = 80 g), sonst steht z. B. „50 g + 2 EL“ da. Ein Haken hakt alles ab; **Rückgängig** im Hinweis unten nimmt das Abhaken zurück, auch wenn man sich erst etwas später vertippt hat. Braucht ein Rezept eine Menge und ein anderes dieselbe Zutat „nach Belieben“, steht beides da, z. B. „1 Bund + n.B.“. Abgehakte Einträge bleiben abgehakt, außer ein neu hinzugefügtes Rezept braucht mehr davon. Der Papierkorb bei **Erledigt** räumt abgehakte Einträge weg, **Liste leeren** ganz unten entfernt alles; beides lässt sich mit **Rückgängig** im Hinweis unten zurückholen, ebenso ein Rezept, das von der Liste genommen wurde. Von Hand hinzugefügte Artikel bleiben erhalten, bis sie abgehakt und weggeräumt werden.

## Einkaufsliste in Home Assistant

Die Einkaufsliste kann zusätzlich als To-do-Liste in Home Assistant erscheinen. Dann lässt sie sich auch in der Home-Assistant-App, auf Dashboards, in Widgets und per Sprache nutzen („Füge Milch zur Einkaufsliste hinzu“).

1. In Home Assistant unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** die Integration **Lokale To-do-Liste** hinzufügen und z. B. „Einkaufsliste“ nennen. Am besten eine neue, leere Liste verwenden: offene Einträge einer bestehenden Liste werden beim ersten Abgleich übernommen.
2. Die Entität der Liste (z. B. `todo.einkaufsliste`) in der Konfiguration des Add-ons bei `todo_entity` eintragen und das Add-on neu starten.

Danach gilt in beide Richtungen:

- Offene Artikel stehen in der To-do-Liste in der Reihenfolge des Supermarkts, wie in der App. Menge, Sorte und Kategorie stehen in der Beschreibung, z. B. „500 g · Obst & Gemüse“. So zeigt auch ein Widget der To-do-Liste auf dem Handy die Liste sortiert. (Die Lokale To-do-Liste lässt sich sortieren; eine Liste, die das nicht kann, bleibt in der Reihenfolge, in der die Artikel dazukamen.)
- Abhaken auf einer Seite hakt auf der anderen ab.
- In Home Assistant hinzugefügte Einträge kommen als eigene Artikel in die Einkaufsliste (nach spätestens 15 Sekunden).
- In Home Assistant gelöschte Einträge gelten hier als erledigt; hier weggeräumte Artikel verschwinden auch in Home Assistant.

## Plan in Home Assistant

Das Add-on legt zwei Sensoren an: `sensor.essensplaner_heute` und `sensor.essensplaner_morgen`. Ihr Zustand sind die geplanten Gerichte, z. B. „Linsensuppe, Pfannkuchen“, oder „Nichts geplant“. Die Attribute enthalten das Datum, jedes Gericht mit Mahlzeit und Portionen sowie unter `frozen` und `meat_fish` die Zutaten der Kategorien „Tiefkühl“ und „Fleisch & Fisch“ und unter `thaw` die im Planer als „Liegt im Tiefkühler“ markierten (jeweils ohne Reste-Tage).

So lässt sich der Plan auf einem Dashboard anzeigen (Karte **Entität**), per Sprache abfragen oder in Automationen nutzen, z. B. als morgendliche Benachrichtigung „Heute gibt es …“. Die Sensoren werden nach jeder Änderung in der App (auch an Rezepten, der Einkaufsliste oder beim Wiederherstellen einer Sicherung), um Mitternacht und alle zehn Minuten aktualisiert. Abschalten über die Option `plan_sensors`: Beim nächsten Start des Add-ons werden beide Sensoren aus Home Assistant entfernt, damit Automationen keinen veralteten Plan lesen.

**Mit dem Mosquitto-Add-on** (MQTT-Broker, mit der MQTT-Integration) werden die beiden Sensoren richtige Entitäten des Geräts „Essensplaner“: Sie lassen sich umbenennen, einem Bereich zuordnen oder ausblenden und sind nach einem Neustart von Home Assistant sofort wieder da. Das Add-on findet Mosquitto von selbst (innerhalb von fünf Minuten nach dessen Installation); die Namen `sensor.essensplaner_heute` und `_morgen` bleiben. **Ohne Mosquitto** sind es einfache Zustände: Nach einem Neustart von Home Assistant fehlen sie kurz, bis das Add-on sie wieder schreibt (höchstens eine Minute).

### Fertige Automationen

Drei Vorlagen (Blueprints) lassen sich mit einem Klick in Home Assistant übernehmen. Danach unter **Einstellungen → Automationen & Szenen → Blueprints** die Vorlage antippen, das Handy (und die Uhrzeit) wählen und speichern.

- **Was gibt es heute?** Benachrichtigung zu einer festen Uhrzeit (Standard 8 Uhr), z. B. „Mittag: Linsensuppe · Abend: Chili (Reste)“. Ist nichts geplant, kommt nichts. [Blueprint übernehmen](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJim2506%2Fhome-assistant-addons%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fessensplaner%2Fheute.yaml)
- **Ans Auftauen erinnern:** Am Vorabend (Standard 20 Uhr) eine Erinnerung, was für die Gerichte von morgen aus dem Tiefkühler muss, z. B. „Hackfleisch, Erbsen (Bolognese)“. Berücksichtigt die im Planer als „Liegt im Tiefkühler“ markierten Zutaten und die der Kategorie „Tiefkühl“; auf Wunsch („Immer an Fleisch und Fisch erinnern“) auch alles aus „Fleisch & Fisch“. [Blueprint übernehmen](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJim2506%2Fhome-assistant-addons%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fessensplaner%2Fauftauen.yaml)
- **Timer abgelaufen:** Endet ein Timer aus dem Kochmodus, kommt eine Benachrichtigung aufs Handy, z. B. „Timer 10 Min. ist abgelaufen – Cremige Tomaten-Pasta“, auch wenn der Essensplaner geschlossen oder der Bildschirm gesperrt ist. Das Add-on meldet dafür das Ereignis `essensplaner_timer_finished` (mit Bezeichnung, Rezept und dem Benutzer, der den Timer gestartet hat); eigene Automationen können es ebenso nutzen, etwa für eine Durchsage. [Blueprint übernehmen](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJim2506%2Fhome-assistant-addons%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fessensplaner%2Ftimer.yaml)

Die Vorlagen brauchen die Home-Assistant-App auf dem Handy, die ersten beiden außerdem eingeschaltete Sensoren (`plan_sensors`).

## Mit dem Ernährungstagebuch

Das zweite Add-on dieses Repositorys, das **Ernährungstagebuch**, ist ein privates Ernährungstagebuch pro Home-Assistant-Benutzer. Sind beide installiert und gestartet, finden sie sich von selbst:

- **Gegessen?** steht im Planer an jeder Mahlzeit bis heute. Antippen trägt eine Portion des Rezepts mit seinen Nährwerten in das Tagebuch der Person ein, die tippt; danach steht dort **Gegessen**. Nochmal tippen (oder **Rückgängig**) nimmt den Eintrag wieder heraus. Bei Einträgen ohne Rezept oder Rezepten ohne bekannte kcal fragt die App nach den kcal einer Portion. Im **Kochmodus** steht **Gegessen** beim letzten Schritt.
- **Produkte** liegen dann im Ernährungstagebuch: Deine bisherigen Produkte werden einmal dorthin übernommen, mit ihren Zutaten. Die Seite **Produkte und Nährwerte** funktioniert wie bisher, und Produkte, die im Ernährungstagebuch gescannt werden, stehen hier zur Auswahl. Dazu kommen seine **allgemeinen Lebensmittel** ohne Strichcode (Lauch, Banane, Vollkornbrot, …): Bei einer Zutat gleichen Namens werden sie angeboten, und das Rezept rechnet dann mit ihren Werten statt mit einer Schätzung. Wird ein Produkt hier gelöscht, ist es auch dort weg (eingetragene Mahlzeiten behalten ihre Werte).
- Im Ernährungstagebuch stehen deine Rezepte mit ihren kcal pro Portion unter „Aus dem Essensplaner“.

Ist das Ernährungstagebuch nicht installiert oder gestoppt, gibt es kein „Gegessen?“. Ist es nur gestoppt, siehst du deine Produkte weiter, aber auf dem Stand vom Umzug ins Ernährungstagebuch, und die Rezepte rechnen mit diesen. Hinzufügen, ändern, löschen oder mit einer Zutat verknüpfen kannst du sie erst, wenn es wieder läuft; die App sagt es dazu. Ist es gar nicht (mehr) installiert, nimmt der Essensplaner seine eigenen Produkte, und alles geht wie ohne Ernährungstagebuch. Installierst du es später wieder, ziehen sie noch einmal dorthin um. Hat es dann noch seine alten Daten (aus einem Backup von Home Assistant), kommt nur dazu, was du inzwischen geändert hast.

Für die Verbindung braucht das Add-on Zugriff auf die Supervisor-API (`hassio_api`); damit liest es nur, ob und wo das Ernährungstagebuch läuft. Liegen die Produkte im Ernährungstagebuch, enthält die Backup-Datei sie von dort, mit ihren Bildern und Zutaten-Verknüpfungen. Dafür muss das Ernährungstagebuch laufen: Ist es gestoppt oder nicht erreichbar, wird keine Datei gesichert, und die App sagt es dazu. Ist es gar nicht mehr installiert, enthält die Datei die eigenen Produkte des Essensplaners. Beim Einspielen landen die Produkte wieder im Ernährungstagebuch (ein Produkt mit derselben EAN wird nicht doppelt angelegt); dafür muss das Ernährungstagebuch laufen, sonst wird nichts eingespielt. (Ist es nicht mehr installiert oder wurden die Produkte noch nie dorthin übernommen, landen sie im Essensplaner und ziehen beim nächsten Start des Ernährungstagebuchs um.)

## Einkaufen ohne Empfang

Ist die Einkaufsliste einmal geöffnet, funktioniert sie auch in Funklöchern weiter. Abhaken, Artikel hinzufügen und Erledigtes wegräumen (auch dessen **Rückgängig**) werden sofort angezeigt und automatisch übertragen, sobald wieder Verbindung besteht. Oben steht dann „Offline“ und wie viele Änderungen noch warten, wie im Ernährungstagebuch; offline hinzugefügte Artikel sind mit einer Uhr markiert. Die wartenden Änderungen bleiben auch erhalten, wenn die App zwischendurch geschlossen wird. Nur wenn der Speicher auf dem Handy voll ist (der Browser gibt Home Assistant und seinen Add-ons zusammen etwa 5 MB), bleiben neue Änderungen ohne Verbindung bloß, bis du die App schließt; die App sagt es dann dazu. Mit Verbindung wird alles wie sonst übertragen.

Ohne Verbindung nicht möglich: die App neu öffnen (sie läuft über Home Assistant), Rezepte von der Liste nehmen, ihre Portionen ändern oder ihre Zutaten auswählen, Menge oder Kategorie eines Artikels ändern und die ganze Liste leeren. Die App sagt dann „Dafür ist eine Verbindung zu Home Assistant nötig.“

## Aussehen

Der Essensplaner übernimmt Farben und Hell-/Dunkelmodus des in Home Assistant eingestellten Designs; ein Wechsel des Designs wirkt sofort.

## KI-Nutzung und Kosten

Jede Anfrage an Claude kostet Geld über den API-Key des Add-ons. In den **Sammlungen** unter **⋮** → **KI-Nutzung und Kosten** steht jeder Aufruf mit Zweck (z. B. Rezept-Import, Zeiten und Nährwerte), Modell, Tokens und den Kosten, dazu die Summe pro Monat. Die Kosten sind zum Listenpreis von Anthropic geschätzt; was wirklich abgerechnet wird, steht in der Anthropic Console.

Ein Rezept-Import kostet mit `claude-sonnet-5-5` grob 1 bis 3 US-Cent. Die einfachen Aufgaben laufen über `model_simple` und kosten mit `claude-haiku-5-5` meist weniger als 0,1 Cent.

## Daten

Rezepte, Plan und Liste liegen im Add-on-Datenordner und sind in Home-Assistant-Backups enthalten. Während eines Backups hält Home Assistant das Add-on kurz an, damit die Datenbank vollständig gesichert wird; danach startet es von selbst wieder. Bevor ein Update die Datenbank umbaut, legt das Add-on daneben eine Kopie an (`meal_planner.db.before-vN.bak`).

**Sichern und wiederherstellen** (in den Sammlungen unter **⋮**) lädt alles als eine Datei herunter, z. B. für einen Umzug auf eine andere Home-Assistant-Installation: Rezepte mit Fotos, Bewertungen, Schlagwörtern und Notizen, Sammlungen, Vorrat, Produkte, den Plan, die Einkaufsliste, die geschätzten Nährwerte der Zutaten und die oft von Hand eingetragenen Artikel. **Aus Datei wiederherstellen** fügt hinzu, was es noch nicht gibt: Rezepte mit gleichem Titel und Link werden übersprungen, ein Planeintrag am selben Tag mit demselben Rezept auch; nichts wird überschrieben. Ältere Sicherungsdateien (nur Rezepte) lassen sich weiter einspielen.
