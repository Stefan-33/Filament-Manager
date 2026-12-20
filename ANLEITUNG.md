# Spulwerk – Filament-Manager für Kobra X und Kobra 3 V2

Spulwerk läuft auf deinem Windows-PC. Am PC und am Handy öffnest du es im Browser.
Es gleicht sich alle 3 Minuten mit der Anycubic Cloud ab und zieht die Gramm fertiger
oder abgebrochener Drucke automatisch von der richtigen Spule ab.

## Starten
1. Doppelklick auf **start.bat**. Beim ersten Mal installiert es kurz ein paar Bausteine.
2. Der Browser öffnet sich mit `http://localhost:8765`.
3. Das schwarze Fenster offen lassen. Darin steht auch die Adresse fürs Handy.
4. Fragt Windows nach der Firewall: **Private Netzwerke erlauben**, sonst kommt das Handy nicht rein.

Der Anycubic Slicer muss auf diesem PC einmal angemeldet sein. Spulwerk nimmt dessen Anmeldung.

## Automatisch beim Hochfahren starten

1. Doppelklick auf **`autostart_einrichten.bat`** (einmalig).
2. Ab jetzt startet Spulwerk bei jeder Anmeldung am PC **unsichtbar im Hintergrund** – kein schwarzes Fenster mehr.
3. Öffnen am PC: `http://localhost:8765` (als Lesezeichen speichern) oder wie gewohnt `start.bat` – die merkt, dass Spulwerk schon läuft, und öffnet nur den Browser.
4. Handy-Adresse: steht in Spulwerk unter **Daten**.

- Beenden: **`spulwerk_beenden.bat`**
- Autostart wieder ausschalten: **`autostart_entfernen.bat`**
- Meldungen im Hintergrund-Betrieb: `app\data\spulwerk.log`

## Alte Spulwerk-Daten übernehmen
1. Im alten Spulwerk: **Daten → Komplettes Backup kopieren**.
2. Im neuen Spulwerk: **Daten**, Text ins Feld einfügen, **Backup einspielen**.
3. Danach unter **Drucker** prüfen, welche Spule in welchem Slot steckt.

## So wird abgezogen
- **Kobra 3 V2:** von der Spule im Slot „Kobra 3 V2“.
- **Kobra X:** von den Spulen in „Kobra X · 1–4“. Die Cloud speichert nicht, welche Datei-Farbe in
  welchen Slot ging. Spulwerk schätzt das über Material und Farbe und markiert den Druck mit
  **„bitte prüfen“**. Ein Tipp auf **Prüfen** zeigt die Zuordnung. Ändern bucht die Gramm um.
- **Abgebrochen:** Abgezogen wird nur, was wirklich verbraucht wurde (laut Drucker).
- Drucke von vor dem ersten Start werden nicht abgezogen.

## Spulen erfassen
- **Spule hinzufügen**, oder bei gleichen Spulen **Kopie** an einer vorhandenen Spule.
- **Etikett** druckt einen QR-Code. Mit der Handy-Kamera scannen: die Spule öffnet sich,
  du kannst sie wiegen oder direkt in einen Slot legen.

## Einkaufsliste, Bestand und Preise

- **Spulen → Einkaufsliste:** Sorten (Marke + Material + Farbe), von denen zusammen nur noch wenig da ist. Neue Ersatzspulen im Regal werden mitgezählt. Die Grenze stellst du unter Daten → „Warnen ab Restgewicht“ ein. Pro Sorte gibt es Links zum Preisvergleich auf idealo.de und zur Suche auf Amazon.de.
- **Spulen → Bestand nach Sorte:** gleiche Spulen zusammengefasst, z. B. „2 Spulen · 1 angefangen, 1 neu“.
- **Daten → Preise:** Preis pro 1-kg-Spule für eine Marke und ein Material eintragen. Die Kosten bisheriger Drucke werden neu berechnet und erscheinen in der Statistik.
- **Drucker:** Reicht das Filament für einen laufenden Druck nicht, erscheint ein oranger Hinweis an der Druckerkarte.

## Handy-Nachrichten

1. App **ntfy** auf dem Handy installieren.
2. In Spulwerk unter Daten → Handy-Nachrichten auf **Thema erzeugen** und **Speichern** tippen.
3. In der ntfy-App auf **+** tippen und genau dieses Thema eintragen.
4. **Test senden** antippen.

Nachrichten kommen, wenn ein Druck fertig ist, eine Spule fast leer wird oder das Filament für einen laufenden Druck nicht reicht. Das funktioniert nur, solange Spulwerk auf dem PC läuft.

## Daten
Alles liegt in `app\data\spulwerk.db`. Jeden Tag entsteht eine Sicherung in `app\data\backups`
(die letzten 30 bleiben).
