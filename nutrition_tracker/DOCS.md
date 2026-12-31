# Ernährungstagebuch

Kalorien und Nährwerte festhalten: Lebensmittel per Strichcode, Suche oder Schnelleintrag ins Tagebuch eintragen, mit Tageszielen für kcal, Fett, Kohlenhydrate und Eiweiß. Jede Person in Home Assistant hat ihr eigenes, privates Tagebuch; die Produkte teilen sich alle.

Reiter: **Übersicht**, **Tagebuch**, **Rezepte**, **Bericht**, **Profil** (dort auch **Produkte und Nährwerte**).

Das Add-on funktioniert allein. Ist auch der Essensplaner installiert, arbeiten beide zusammen (siehe [Mit dem Essensplaner](#mit-dem-essensplaner)).

## Konfiguration

| Option | Beschreibung |
|---|---|
| `anthropic_api_key` | Optional. API-Key von Anthropic. Wird gebraucht, um Packungsfotos auszulesen, Strichcodes auf Fotos zu lesen (falls das Handy es nicht selbst kann) und Nährwerte allgemeiner Lebensmittel zu schätzen. Scannen, Open Food Facts und das Tagebuch funktionieren ohne. |
| `model` | Claude-Modell zum Auslesen der Packungsfotos. Leer (Standard, empfohlen): das Add-on nimmt sein Standardmodell, derzeit `claude-sonnet-5-5`, und wechselt mit Updates auf neuere. Ein Modell, das Anthropic nicht (mehr) kennt, ersetzt das Add-on durch sein Standardmodell und zeigt das unter KI-Nutzung. |
| `model_simple` | Günstigeres Claude-Modell für einfache Aufgaben: Schätzungen allgemeiner Lebensmittel, Strichcodes auf Fotos. Standard: `claude-haiku-5-5` (etwa ein Zwanzigstel des Preises). Leer lassen, um dafür auch `model` zu nehmen. |
| `claude_daily_limit` | Höchstens so viele Anfragen an Claude pro Person und Tag (Packung oder Strichcode lesen, Lebensmittel schätzen). Standard: 50, 0 = keine Grenze. Unabhängig davon sind es höchstens 10 pro Minute. |
| `log_level` | Wie ausführlich das Protokoll des Add-ons ist: `debug`, `info`, `warning` oder `error`. Standard: `info`. Jede einzelne Anfrage steht erst bei `debug` im Protokoll. |

## Personen und Privatsphäre

Das Add-on erkennt, wer in Home Assistant angemeldet ist. Tagebuch, Ziele, Gewicht und Maße, Favoriten und die zuletzt gesuchten Produkte sieht nur diese Person. Produkte (mit ihren Nährwerten) sind für alle in diesem Home Assistant gleich. Eigene Rezepte sind privat, bis du sie teilst (siehe unten).

Unter **Profil** steht, als wer du angemeldet bist. Steht dort „Kein Home-Assistant-Benutzer erkannt“, wird alles unter „Ich“ gespeichert, und alle, die das Add-on so öffnen, teilen sich ein Tagebuch.

Gut zu wissen: Wer Home Assistant verwaltet, kann die Datenbank des Add-ons (und jedes Backup) lesen. Privat heißt hier: Die App zeigt jeder Person nur ihre eigenen Daten.

## Ziele

**Profil** → Ziele pro Tag für kcal, Fett, Kohlenhydrate und Eiweiß eintragen, **Speichern**. Ein leeres Feld oder 0 heißt: kein Ziel. Das Wochenziel ist 7 × das Tagesziel. Größe, Start- und Zielgewicht braucht der **Bericht** (BMI und Fortschritt).

Unter **Mahlzeiten** stehen die Uhrzeiten, ab denen ein Eintrag zu Mittag bzw. Abend gehört (Standard 11 und 15 Uhr; Frühstück beginnt um 0 Uhr). Die Mahlzeiten heißen wie im Essensplaner: Frühstück, Mittag, Abend. Änderst du die Zeiten, wandern die bisherigen Einträge aller Tage in die Mahlzeit, zu der ihre Uhrzeit jetzt gehört; Einträge, die du selbst einer anderen Mahlzeit zugeordnet hast (über das **+** einer Mahlzeit, die Wahl der Mahlzeit oder **verschieben**), bleiben, wo sie sind. Die Meldung nennt, wie viele Einträge neu zugeordnet wurden; **Rückgängig** stellt sie zurück, die neuen Zeiten bleiben.

## Übersicht und Woche

Oben in **Übersicht** und **Tagebuch** steht die Woche von Montag bis Sonntag. Der Ring um jeden Tag zeigt, wie viel vom kcal-Ziel gegessen ist; rot heißt: über dem Ziel, grün: Ziel eingehalten. Grün wird ein Tag erst, wenn er vorbei ist, und nur ab 80 % des Ziels: Bei weniger fehlen vielleicht Einträge. Verglichen wird immer mit dem Ziel, das jetzt im Profil steht; ein neues Ziel kann also auch vergangene Tage umfärben. Tag antippen, um ihn anzusehen; die Pfeile gehen einen Tag weiter, der Tag in der Mitte öffnet den Kalender, und **Zu heute** darunter springt zurück. Der Planer des Essensplaners blättert seine Wochen genauso.

- **Dein Tag:** gegessen gegen das Ziel, darunter Fett, Kohlenhydrate und Eiweiß gegen ihre Ziele, und woher die kcal kommen (Gramm, kcal und Anteil, mit „davon Zucker“).
- **Deine Woche:** ein Balken pro Tag, rot und grün wie die Ringe (die gestrichelte Linie ist das Tagesziel), eine Tabelle mit gegessen / Ziel, Differenz und Prozent pro Tag, darunter die Summe der Woche, das Wochenziel (7 × Tagesziel), was übrig ist, wie viel erreicht ist und der Durchschnitt pro Tag (über die Tage mit Einträgen).

Im **Tagebuch** zeigt die Karte oben für kcal, Fett, Kohlenhydrate und Eiweiß, was noch übrig ist oder wie viel zu viel.

## Eintragen

Im **Tagebuch** auf **+** neben Frühstück, Mittag oder Abend tippen (oder auf das große **+** unten rechts: dann nach der Uhrzeit; es weicht beim Scrollen nach unten aus).

- **Suche:** Tippen sucht in den Produkten; was du oft isst, steht oben, danach Namen, die mit dem Wort anfangen. Dazu gehören 168 **allgemeine Lebensmittel** ohne Strichcode (Obst, Gemüse, Brot, Fleisch, Milchprodukte, passierte Tomaten, …), markiert mit „allgemein“. Sie finden sich auch unter anderen Namen („Porree“, „Karotte“, „Hüttenkäse“) und in der Mehrzahl („Tomaten“). Hat eins ein Stückgewicht, steht die Menge gleich auf „1 Stück“. Finden sich nur wenige Produkte, sucht die App nach einer kurzen Tipp-Pause von selbst bei **Open Food Facts** (der offenen Produktdatenbank) und zeigt die Treffer darunter; sonst sucht **Bei Open Food Facts suchen** dort auf Antippen. Open Food Facts erlaubt nur wenige Suchen pro Minute; sind sie verbraucht, steht das dort, und es geht kurz darauf weiter. Finden sich wenige eigene Produkte, stehen darunter Treffer aus dem **Bundeslebensmittelschlüssel**, der deutschen Nährwerttabelle mit über 7.000 Lebensmitteln und Gerichten (z. B. „Gulasch“, „Erbsensuppe“); Zubereitungen wie „gekocht“ oder „tiefgefroren“ nur, wenn du sie mit eintippst. Antippen macht daraus ein Produkt, das ab dann bei deinen steht. Für Lebensmittel, die nirgends stehen, **„…“ allgemein schätzen**, z. B. „Kartoffeln, gekocht“. Geschätzte Werte sind als „geschätzt“ markiert; prüfe sie vor dem Speichern.
- **Strichcode:** Das Strichcode-Symbol neben der Suche öffnet die Kamera (Chrome auf Android liest den Code live). Sonst den Strichcode fotografieren oder die Nummer eintippen. Live scannen geht nur, wenn Home Assistant über **https** geöffnet ist: Die Companion-App nimmt zu Hause oft die http-Adresse, dann zeigt der Scanner keine Kamera, sondern sagt das. Abhilfe: in den Einstellungen der Companion-App beim Server keine eigene Adresse fürs Heimnetz (interne URL) eintragen, dann nimmt sie auch zu Hause die https-Adresse; oder den Strichcode fotografieren. Kennt Open Food Facts das Produkt nicht, fotografierst du Vorderseite und Nährwerttabelle; Name und Werte werden ausgelesen.
- **Kürzlich eingetragen:** Bei leerer Suche stehen die Produkte und Rezepte (auch die aus dem Essensplaner), die du zuletzt in dieser Mahlzeit gegessen hast, mit der letzten Menge; darunter unter „andere Mahlzeiten“, was du zuletzt zu den anderen Mahlzeiten eingetragen hast. **+** trägt sie mit derselben Menge sofort noch einmal ein, in die Mahlzeit, für die du gerade einträgst; gibt es die Portion oder Einheit beim Produkt nicht mehr, öffnet sich stattdessen die Mengeneingabe. Beim Suchen einer Zutat für ein Rezept stehen hier die zuletzt eingetragenen Produkte.
- **Zuletzt gesucht** und **Favoriten** (Herz im Eintragen-Dialog) helfen, Produkte schnell wiederzufinden.
- **Rezepte:** eigene und mit dir geteilte Rezepte; auch die Suche findet sie. Eingetragen wird in Portionen oder in Gramm.
- **Schnelleintrag:** Nur ein Name und die kcal, z. B. für ein Stück Kuchen unterwegs. Fett, Kohlenhydrate und Eiweiß sind optional.

Nach der Wahl eines Produkts: Menge und Einheit (g, ml, eine Portion wie „Scheibe (40 g)“, Stück oder Packung), Mahlzeit und Uhrzeit wählen, **Eintragen**. kcal und Nährwerte rechnen sich beim Tippen mit.

Ein Eintrag behält die Werte, mit denen er eingetragen wurde: Änderst du später das Produkt, bleibt das Tagebuch, wie es war.

## Ändern, verschieben, kopieren

- **Eintrag antippen:** Menge, Uhrzeit oder Mahlzeit ändern oder **Löschen** (mit **Rückgängig**).
- **Eintrag nach links wischen:** löscht ihn sofort, ohne Nachfrage; **Rückgängig** in der Meldung holt ihn zurück. Kurz oder schräg gewischt passiert nichts.
- **Auswählen** (Häkchen-Symbol oben): Einträge auswählen (oder eine ganze Mahlzeit über den Kreis davor), dann **verschieben** (an einen anderen Tag oder in eine andere Mahlzeit), **kopieren** oder **löschen**. Jedes lässt sich rückgängig machen.
- **Kopieren-Symbol oben:** einen ganzen Tag oder eine Mahlzeit von einem anderen Tag übernehmen, z. B. das Frühstück von gestern.

## Rezepte

Reiter **Rezepte** → **+** (**Rezept hinzufügen**, unten rechts): Name, Zahl der Portionen und die Zutaten (**Zutat suchen** sucht in den Produkten und bei Open Food Facts, **Scannen** fügt ein Produkt per Strichcode hinzu), jeweils mit Menge und Einheit. Der Editor sieht aus wie der des Essensplaners. kcal pro Portion rechnen sich mit. Beispiele: „Milch mit Proteinpulver“ (1 Portion) oder ein Auflauf (5 Portionen).

**Ohne Produkt:** Für Kleinigkeiten wie eine Prise Salz oder einen Esslöffel Öl braucht es kein Produkt: **Ohne Produkt** antippen, Name und kcal eintragen und wie oft es dazukommt (z. B. „Olivenöl (1 EL)“, 90 kcal, 2 ×). Es zählt zu den kcal, aber nicht zum Gewicht.

**Foto:** Im Editor **Foto** antippen und ein Bild aufnehmen oder auswählen; **Entfernen** nimmt es wieder heraus. Das Foto steht in der Liste, im Rezept und bei den Einträgen im Tagebuch.

**Gewicht fertig:** Ändert sich das Gewicht beim Kochen (Nudeln nehmen Wasser auf, Soße kocht ein), das fertige Gericht wiegen und hier eintragen. Dann stimmt das Eintragen in Gramm; ohne Angabe gilt die Summe der Zutaten.

Rezept antippen: Werte pro Portion, Zutaten, **Eintragen** (in den Tag, der im Tagebuch gewählt ist), oben das Herz für die Favoriten und der Stift zum **Bearbeiten**, darunter **Teilen**. **Löschen** steht im Editor, wie beim Essensplaner.

**Zutaten einzeln eintragen:** Isst du diesmal etwas anders als im Rezept, z. B. den Shake mit 400 ml statt 300 ml Milch und 40 g statt 30 g Pulver: im Rezept **Zutaten einzeln eintragen** antippen. Es zeigt die Zutaten für eine Portion; Mengen und Einheiten lassen sich ändern, ✕ lässt eine Zutat weg, die Summe rechnet mit. **Eintragen** macht aus jeder Zutat einen eigenen Eintrag; das Rezept bleibt, wie es ist. **Rückgängig** nimmt alle wieder heraus.

**Teilen:** Ein neues Rezept siehst nur du. Unter **Teilen** wählst du „Alle in diesem Home Assistant“ oder bestimmte Personen (alle, die das Ernährungstagebuch schon einmal geöffnet haben); „Nur ich“ nimmt das Teilen zurück. Geteilte Rezepte stehen bei den anderen unter „Mit mir geteilt“ mit „von <Name>“. Sie können sie eintragen und als Favorit merken, aber nicht ändern; **Als eigenes Rezept kopieren** macht eine eigene Kopie zum Anpassen. Nichts verlässt dein Home Assistant.

Ändert sich ein Produkt, rechnen Rezepte mit den neuen Werten. Einträge im Tagebuch behalten ihre Werte, auch wenn das Rezept später geändert, nicht mehr geteilt oder gelöscht wird.

## Bericht

Reiter **Bericht**: **Gewicht**, **Hüfte** und **Taille**, jeweils ein Wert pro Tag.

- Oben der letzte Wert. Beim Gewicht dazu: wie viel seit dem Start, ein Balken vom Start- zum Zielgewicht („noch 4,6 kg bis zum Ziel“) und der BMI (dafür die Größe im Profil angeben). Startgewicht ist das aus dem Profil, ohne Angabe das erste eingetragene Gewicht.
- **Heute:** Wert eintippen oder mit **−** und **+** anpassen (0,1 kg bzw. 0,5 cm), dann **Eintragen**. Noch einmal am selben Tag ersetzt den Wert.
- Darunter der Verlauf über 1 Monat bis 1 Jahr (gestrichelt: das Zielgewicht) und die Liste mit Datum, BMI und Veränderung zum Wert davor. Wert antippen zum Ändern (auch des Tages) oder Löschen; **+** trägt einen Wert für einen anderen Tag nach.

Auch Gewicht und Maße sieht nur die eigene Person.

## Ohne Verbindung

Das Ernährungstagebuch merkt sich auf dem Handy deine letzten zwei Wochen, die Produkte, Rezepte, Favoriten und was du zuletzt eingetragen hast. Bricht die Verbindung zu Home Assistant ab (Kantine, Zug, Keller), geht es weiter:

- **Eintragen, ändern, verschieben, kopieren, löschen** funktionieren wie sonst. Oben steht „Offline“ und wie viele Änderungen warten; noch nicht übertragene Einträge haben eine kleine Uhr. Sobald Home Assistant wieder erreichbar ist, wird alles übertragen. Wurde ein Produkt oder Rezept inzwischen auf einem anderen Gerät oder im Essensplaner gelöscht, bleibt der Eintrag mit den Werten vom Handy erhalten, wie bei gelöschten Produkten.
- **Ältere Tage**, die nicht auf dem Handy sind, zeigen einen Hinweis; in der Woche haben sie einen gestrichelten Ring und Balken und „–“ in der Tabelle, und die Summen der Woche erscheinen erst mit Verbindung.
- **Suche** findet dann nur, was schon auf dem Handy ist (eigene Produkte und Rezepte).
- **Strichcode:** Ist das Produkt schon bekannt, geht es normal weiter. Sonst merkt sich die App den Strichcode mit der Menge als „Unbekanntes Produkt“ und trägt es mit Verbindung über Open Food Facts ein. Kennt Open Food Facts es nicht, antippen und mit Fotos oder von Hand anlegen. Sind für das Produkt keine kcal bekannt, bleibt es ebenso stehen: antippen und im Produkt ergänzen, dann wird es mit seiner Menge und Uhrzeit eingetragen.
- **Gewicht und Maße** lassen sich offline eintragen, ändern und löschen; der Bericht zeigt sie gleich, mit einer kleinen Uhr und „Noch nicht übertragen“, bis sie übertragen sind.
- **Nur mit Verbindung:** Suche im Bundeslebensmittelschlüssel und bei Open Food Facts, Schätzen, Fotos auslesen, Produkte und Rezepte anlegen oder ändern, Teilen, Favoriten und das Profil.

Die App selbst lässt sich nur mit Verbindung zu Home Assistant öffnen; offline weiter geht es, solange sie offen ist. Was noch nicht übertragen ist, bleibt auch nach dem Schließen auf dem Handy und wird beim nächsten Öffnen gesendet. Nur wenn der Speicher auf dem Handy voll ist (der Browser gibt Home Assistant und seinen Add-ons zusammen etwa 5 MB), bleiben neue Änderungen ohne Verbindung bloß, bis du die App schließt; die App sagt es dann dazu. Mit Verbindung wird alles wie sonst übertragen.

## Mit dem Essensplaner

Sind beide Add-ons aus diesem Repository installiert und gestartet, finden sie sich von selbst; einzustellen ist nichts. Unter **Profil** steht dann „Verbunden mit dem Essensplaner“.

- **Gegessen?** im Planer des Essensplaners (und **Gegessen** am Ende des Kochmodus) trägt eine Portion des Rezepts in dein Tagebuch ein, mit den Nährwerten pro Portion, wie der Essensplaner sie berechnet. Es zählt die Person, die tippt. Die Mahlzeit kommt aus dem Plan (Frühstück, Mittag, Abend), sonst nach der Uhrzeit. Hat ein Eintrag kein Rezept oder sind keine kcal bekannt, fragt der Essensplaner nach den kcal einer Portion. Nochmal tippen nimmt den Eintrag wieder heraus.
- **Rezepte** und **Eintragen** → **Rezepte** zeigen die Rezepte des Essensplaners mit bekannten kcal unter „Aus dem Essensplaner“. Sie werden in Portionen eingetragen; ändern lassen sie sich nur im Essensplaner. „geschätzt“ heißt: die Werte sind eine Schätzung für das ganze Gericht.
- **Produkte** gibt es nur noch hier: Der Essensplaner rechnet seine Rezepte mit diesen Produkten, und was dort gescannt wird, steht auch hier. Seine bisherigen Produkte werden einmal hierher übernommen, mit den Zutaten, für die sie gelten. Ein Produkt mit derselben EAN, das es hier schon gibt, bleibt, wie es ist.

Dafür braucht das Add-on Zugriff auf die Supervisor-API von Home Assistant (`hassio_api`); damit liest es nur, ob und wo der Essensplaner läuft.

## In Home Assistant

Unter **Profil** → **In Home Assistant** macht **Meine Werte als Sensoren** sechs Sensoren aus deinem Tag, z. B. für ein Dashboard oder eine Automation. Der Name kommt von deiner Person in Home Assistant (z. B. `jona`):

- `sensor.ernaehrung_jona_kcal_heute`: heute eingetragene kcal; als Attribute das Ziel, was übrig ist, und die Zahl der Einträge
- `sensor.ernaehrung_jona_kcal_uebrig`: kcal bis zum Tagesziel (negativ, wenn drüber)
- `sensor.ernaehrung_jona_eiweiss_heute`, `_kohlenhydrate_heute`, `_fett_heute`: Gramm heute
- `sensor.ernaehrung_jona_gewicht`: zuletzt eingetragenes Gewicht, mit Datum und BMI

Die Sensoren ändern sich gleich nach jedem Eintrag, um Mitternacht und sonst alle zehn Minuten. Mit dem Mosquitto-Add-on (MQTT-Broker, mit der MQTT-Integration) sind sie richtige Entitäten, je Person ein Gerät „Ernährung Jona“: umbenennbar, einem Bereich zuzuordnen und nach einem Neustart von Home Assistant sofort wieder da; die Namen bleiben. Ohne Mosquitto fehlen sie nach einem Neustart von Home Assistant höchstens eine Minute. Sie sind aus, bis du sie einschaltest, denn **Sensoren kann jeder Benutzer dieses Home Assistant sehen**; das Tagebuch selbst bleibt privat. Ausschalten entfernt sie wieder. Dafür braucht das Add-on Zugriff auf die API von Home Assistant (`homeassistant_api`); es schreibt damit nur diese Sensoren.

**Ans Eintragen erinnern:** Abends (Standard 20 Uhr) eine Benachrichtigung aufs Handy, wenn heute weniger als eine Grenze (Standard 800 kcal) eingetragen ist, z. B. „Heute erst 450 kcal eingetragen. Fehlt noch etwas?“. Braucht den Sensor „kcal heute“. [Blueprint übernehmen](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FJim2506%2Fhome-assistant-addons%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fernaehrungstagebuch%2Feintragen.yaml)

## Produkte

Unter **Profil** → **Produkte und Nährwerte** (dieselbe Seite wie im Essensplaner): alle Produkte mit ihren Werten pro 100 g; die allgemeinen Lebensmittel stehen zusammengeklappt unter **Allgemeine Lebensmittel** (der Filter findet sie auch). Ihre Werte stammen aus dem Bundeslebensmittelschlüssel (BLS) 4.0 des Max Rubner-Instituts, der deutschen Nährstoffdatenbank (Lizenz CC BY 4.0); sie lassen sich wie jedes Produkt ändern. **Produkt scannen** oder **Von Hand** legt eins an; antippen zum Ändern (auch Portionsgrößen wie „Scheibe = 40 g“) oder Löschen. Gelöschte Produkte bleiben in bereits eingetragenen Tagebucheinträgen und in Rezepten erhalten. Wird ein Produkt korrigiert, ändern sich die Rezepte damit. Ein Produkt, das in Rezepten steckt, behält deshalb seine kcal: Ohne sie ließen sich die Rezepte nicht mehr berechnen.

## KI-Nutzung und Kosten

Packungsfotos, Strichcode-Fotos und Schätzungen sind Anfragen an Claude und kosten Geld über den API-Key des Add-ons. Unter **Profil → KI-Nutzung und Kosten** steht jeder Aufruf mit Zweck, Modell, Tokens und den Kosten, dazu die Summe pro Monat, für alle Personen zusammen (ohne Namen). Die Kosten sind zum Listenpreis von Anthropic geschätzt; was wirklich abgerechnet wird, steht in der Anthropic Console.

## Daten

Alles liegt in `/data` des Add-ons (Datenbank `nutrition_tracker.db`, Produktbilder in `thumbs/`) und ist in den Backups von Home Assistant enthalten. Während eines Backups hält Home Assistant das Add-on kurz an, damit die Datenbank vollständig gesichert wird; danach startet es von selbst wieder.

**Profil → Sichern und wiederherstellen** lädt die eigenen Daten als eine Datei herunter, z. B. für einen Umzug auf eine andere Home-Assistant-Installation: alle Tagebucheinträge, Profil und Ziele, Messwerte, eigene Rezepte und Favoriten, dazu alle Produkte mit Fotos. Die Einträge anderer Personen sind nicht darin. **Aus Datei wiederherstellen** fügt die Daten der Person hinzu, die gerade angemeldet ist, und nur, was es noch nicht gibt: Produkte mit derselben EAN (oder ohne EAN mit gleichem Namen und gleicher Marke) werden nicht doppelt angelegt, ein eigenes Rezept gleichen Namens, ein Eintrag, der schon da ist, und ein Messwert eines Tages bleiben, wie sie sind; das Profil kommt nur dazu, wenn noch keins gespeichert ist. Auf derselben Installation lässt sich das Tagebuch so nicht einer anderen Person übertragen: Ein Eintrag, den es dort schon gibt, auch bei einer anderen Person, kommt nicht noch einmal dazu; Messwerte, eigene Rezepte und das Profil kommen nach den Regeln oben dazu. Mahlzeiten, die mit „Gegessen?“ eingetragen waren, werden dabei wieder mit dem Plan des Essensplaners verbunden (am selben Tag dasselbe Gericht) und stehen dort wieder als gegessen; dafür muss der Essensplaner beim Wiederherstellen laufen.
