# ÎncaseazăAI

Aplicație web în limba română pentru urmărirea facturilor în lei. În pagina **Azi**, vezi clienții de contactat, soldul restant, promisiunile din următoarele 30 de zile și sumele disputate. Toate exemplele folosesc date fictive.

## Pornire pe Windows

1. Dacă folosești arhiva, extrage toate fișierele într-un dosar cu drept de scriere. Pentru prima pornire pe un alt calculator Windows x64, instalează Python 3.14 și Node.js cu npm. Ai nevoie de internet la instalarea inițială a dependențelor.
2. Deschide **Porneste.cmd**. Browserul va deschide [aplicația locală](http://127.0.0.1:8765/azi). Dacă serverul este deja pornit, lansatorul redeschide pagina.
3. Apasă **Deschide demonstrația**. Contul local de administrator pentru firma Atelier Demo are acces prin acest buton, fără parolă. Folosește doar date fictive în acest mod.
4. Folosește **Opreste.cmd** pentru a opri serverul și baza locală. Închiderea filei de browser păstrează datele și serverul pornit.

Lansatorul rulează Django prin Waitress, ascultă pe 127.0.0.1 și inițializează PostgreSQL 17 pe portul 55439. Parola bazei și cheia aplicației sunt generate local. Păstrează dosarul `.local` privat. Nu îl distribui. Datele se păstrează la repornire. Comanda `seed_demo` nu resetează modificările și nu dublează facturile.

Pentru pornire din PowerShell în dosarul proiectului poți folosi `python local.py`. Pentru a porni doar baza, folosește `python local.py db`. Dacă porturile sunt deja ocupate de altă instanță, oprește acea instanță înainte să pornești un al doilea proiect local.

## Demonstrație la 10 martie 2027

- În **Azi** apar 2.150 lei restanți, 600 lei promiși și 400 lei în dispută. Selectează **Pregătește mesaj** lângă Nord. Verifică factura F-102, soldul de 750 lei și scadența de 5 martie, apoi copiază mesajul. Aplicația nu expediază nimic. **Confirmă contactul** doar după discuție. Clientul iese din coada de contact pentru restul zilei.
- În **Clienți**, poți selecta mai multe facturi eligibile ale aceluiași client pentru un mesaj comun. Dacă între timp cineva schimbă factura, aplicația blochează copierea ciornei vechi și afișează soldul actual.
- Deschide **Estimare**, apoi data de 15 martie și factura Delta F-101. Istoricul arată plata de 200 lei din 8 martie și promisiunea de 600 lei din 9 martie. Restul de 400 lei din soldul Delta nu are promisiune.
- Adaugă pe F-101 o plată de 250 lei datată 10 martie. Soldul facturii scade la 750 lei, totalul restant la 1.900 lei și estimarea la 350 lei. Administratorul poate anula plata cu motiv pentru a readuce soldul la valoarea precedentă.
- Luna F-103 are o dispută deschisă. Deschide fișa pentru a nota rezoluția. O promisiune suspendată trebuie reconfirmată înainte de a intra din nou în estimare.

Pentru un registru gol, lasă baza pornită și creează o firmă separată. Din PowerShell, rulează comenzile următoare și alege o parolă la solicitare.

```powershell
.venv/Scripts/python manage.py create_company "Firma de probă" administrator
.venv/Scripts/python manage.py create_company "Firma de probă" operator --operator
```

Deconectează-te din meniul profilului și autentifică-te cu noul cont. În **Importuri**, alege `examples/facturi.csv` sau `examples/facturi.xlsx`, verifică asocierea și confirmă. Totalul inițial este 2.350 lei. Repetă importul și verifică cele trei duplicate. Încearcă și `examples/conflict.csv` ori `examples/invalid.csv`. Pentru scenariul complet, înregistrează plata Delta de 200 lei, apoi promisiunea pentru 15 martie și disputa Luna. Momentele de înregistrare manuală urmează ceasul aplicației. Istoricul exact din exemplu este disponibil în Atelier Demo.

Administratorii gestionează și conturile din meniul profilului, secțiunea **Echipa mea**. Operatorii pot consulta registrul, exporta CSV și înregistra plăți, promisiuni, dispute, discuții și contacte. Importurile, anulările și gestionarea conturilor cer drepturi de administrator. Fiecare utilizator aparține unei singure firme.

## Date și reguli de calcul

- CSV în UTF-8 cu separator punct și virgulă. Antetul standard este `cod;client;serie;numar;emitere;scadenta;total;moneda`. Registrul XLSX trebuie să conțină o singură foaie, fără formule, macrocomenzi sau legături externe. Păstrează codurile cu zerouri la început ca text.
- Limitele sunt 5 MB, 5.000 de rânduri de date, 48 de coloane, 256 de caractere pe celulă și 25 MB pentru arhiva XLSX decomprimată. Codul clientului are maximum 48 de caractere, numele 120, seria 32 și numărul 40.
- Date în format AAAA-LL-ZZ sau ZZ.LL.AAAA. Totalul inițial trebuie să fie pozitiv, în RON, cu două zecimale și fără separatori de mii. Excel acceptă și celule numerice întregi. Introdu separat plățile anterioare. Facturile storno nu sunt acceptate.
- Codul extern identifică un client în cadrul firmei. Seria și numărul identifică factura. Duplicate identice se ignoră. La conflict sau eroare corectează fișierul și repetă importul. Registrul nu se modifică parțial.
- Aplicația calculează în bani întregi. Soldul este totalul minus plățile neanulate. Scadența trebuie să fi trecut pentru ca soldul să fie restant. Disputele intră în soldul restant dacă factura a depășit scadența.
- Estimarea include ziua curentă și următoarele 29 de zile, după ora din București. Include suma promisă rămasă, în limita soldului, fără dispute. Contează ordinea înregistrării plăților față de promisiune. O nouă promisiune o înlocuiește pe cea veche. Expirarea readuce factura restantă în coada de contact, cu prioritate.
- Pentru testarea altei zile oprește serviciile și pornește din PowerShell cu `$env:DEMO_DATE='2027-03-16'`, apoi `python local.py`. La 16 martie, fără evenimente noi, Delta apare prima și estimarea este zero. Valoarea implicită locală este 2027-03-10. În pilot aplicația folosește data curentă.
- Ciornele folosesc șabloane locale. Nu există servicii de inteligență artificială externe, expediere de e-mailuri, sincronizare bancară, sincronizare contabilă sau prognoză statistică.

## Pornire alternativă cu Docker Compose

Copiază `.env.example` în `.env`. Pentru `SECRET_KEY` și `POSTGRES_PASSWORD`, generează două valori diferite folosind de două ori `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Fișierul `.env` este folosit de Compose. Lansatorul Windows folosește configurația locală proprie.

```powershell
docker compose up -d --build
docker compose exec web python manage.py seed_demo
docker compose exec web python manage.py test
```

Deschide [instanța Docker](http://127.0.0.1:8000/azi). Migrarea schemei și pregătirea fișierelor statice rulează după ce PostgreSQL este disponibil. Pentru oprire, folosește `docker compose down`. Datele rămân în volumul pgdata. Instanța Windows și cea din Compose folosesc baze separate.

## Teste

Comenzile de mai jos presupun că baza Windows este pornită. Testele Django creează și elimină o bază separată. Pentru browser este necesar Chrome. Dacă este instalat în altă locație, setează variabila `CHROME_PATH` cu drumul către executabil.

```powershell
.venv/Scripts/python manage.py check
.venv/Scripts/python manage.py makemigrations --check --dry-run
.venv/Scripts/python manage.py test
npm.cmd install --prefix browser
.venv/Scripts/python manage.py test ledger.browser_tests
```

Testul în Chrome folosește Playwright la 1.440 și 390 px, două firme fără facturi și o parolă efemeră. Capturile se găsesc în `.work/qa`. Jurnalele de test pot conține răspunsuri 403, 404 și 409 așteptate pentru verificările de acces și mesajele depășite.

## Copie de siguranță și revenire

Înainte de actualizare, oprește accesul utilizatorilor. Salvează codul versiunii curente și o copie a registrului într-un loc privat. Pentru datele exemplu, cu baza pornită, folosește exportul logic Django în UTF-8.

```powershell
.venv/Scripts/python -X utf8 manage.py dumpdata ledger --output .local/registru.json
```

Pentru restaurare, pregătește în PostgreSQL o bază nouă, goală, cu același proprietar. Într-un terminal separat, indică numele bazei noi. Folosește versiunea de cod corespunzătoare copiei.

```powershell
$env:POSTGRES_DB='incaseaza_restaurare'
.venv/Scripts/python manage.py migrate --noinput
.venv/Scripts/python -X utf8 manage.py loaddata .local/registru.json
.venv/Scripts/python manage.py runserver 127.0.0.1:8767 --noreload
```

Compară facturile, conturile, istoricul și cele trei totaluri înainte de a schimba conexiunea. Pentru revenire, pornește versiunea anterioară cu baza restaurată și păstrează baza de dinaintea revenirii până la confirmare. Exportul CSV de pe ecran nu include istoricul și conturile. Într-o instalare de pilot, fă și o copie PostgreSQL completă cu `pg_dump -Fc`, apoi verifică restaurarea cu `pg_restore` într-o bază izolată.

## Înainte de un pilot

Folosește o bază separată de demonstrație și date anonimizate. Configurează `APP_MODE=pilot`, `SECRET_KEY`, `ALLOWED_HOSTS` și parametrii PostgreSQL. Rulează `python manage.py check --deploy` în acel mediu. Profilul de pilot refuză accesul demo, aplică redirecționare HTTPS, cookie-uri securizate, HSTS și DEBUG dezactivat. Publică numai în spatele unui proxy HTTPS controlat care rescrie antetul X-Forwarded-Proto și blochează accesul direct la backend. Verifică domeniul și toate subdomeniile înainte de folosirea HSTS. Autentificarea are o limită de opt încercări pe zece minute per adresă văzută de aplicație. În spatele unui proxy, configurează și limitarea individuală la proxy.

Importul confirmat păstrează amprenta fișierului, asocierea și rezultatele, fără fișierul original. Previzualizările neconfirmate expiră într-o oră. Aplicația le curăță la alt import. Pentru ștergere regulată, programează `python manage.py clear_previews`. Evită informațiile bancare și notele sensibile. Stabilește cu firma perioada de păstrare și data ștergerii datelor și copiilor. Verifică înainte de lansare izolarea firmelor, recuperarea datelor și funcționarea prin HTTPS.

Pictogramele provin din Lucide. Licența este inclusă în `assets/icons/LICENSE`.
