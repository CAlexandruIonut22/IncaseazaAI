# Starea implementării

1. Registru și import. Migrarea inițială aplicată pe PostgreSQL 17. Prima rulare de teste a verificat reimportul, atomicitatea și limitele fișierelor (3/3).

2. Plăți și istoric. Am verificat plata repetată, anularea și două cereri concurente în PostgreSQL. 11 teste trecute, incluzând calculele I1-I5 și suspendarea la dispută.

3. Priorități și mesaje. 14 teste trecute, inclusiv I6, I7, copierea separată de contact și revenirea clientului în ziua următoare.

4. Verificare finală. Am rulat 18 teste Django cu PostgreSQL local și 18 cu profilul de pilot. Toate au trecut, inclusiv I1–I7. Testul separat de browser a trecut pe ambele dimensiuni. Am verificat și restaurarea datelor prin export și import logic într-o bază PostgreSQL nouă. Totalurile au coincis.

## Comenzi verificate

- `python local.py db`, `python manage.py migrate --noinput`, `python manage.py seed_demo` de mai multe ori și `python manage.py collectstatic --noinput`.
- `python manage.py check`, `python manage.py makemigrations --check --dry-run` și `python manage.py test` în mediul virtual.
- `python manage.py test ledger.browser_tests` în Chrome la 1.440 și 390 px. Testul pornește cu firme goale și verifică autentificarea, tastatura, erorile, importurile CSV și XLSX, plata, promisiunea, reîncărcarea, disputa, copierea, confirmarea contactului, filtrarea și exportul.
- `python manage.py check --deploy` și `python manage.py test` cu APP_MODE=pilot, parametri de test pentru conexiune, cheie efemeră și gazde locale.
- `python -X utf8 manage.py dumpdata ledger` și `python -X utf8 manage.py loaddata` cu un fișier intermediar, migrări și verificarea totalurilor în baza separată.
- `node --check assets/app.js` și verificări Ruff pe codul Python cu excepția convenției RUF012 pentru atributele claselor Django.

## Limite

Nu am omis niciun caz I1–I7. Docker nu este instalat pe calculator, deci nu am executat Docker Compose. Am verificat aplicația cu PostgreSQL 17 nativ. Nu am instalat un proxy public, certificat TLS, serviciu de e-mail sau integrare cu banca. Nu am făcut teste cu date reale. Testul de restaurare a acoperit registrul prin Django, nu un backup complet al infrastructurii. Configurarea pentru pilot și procedura de revenire sunt în README.md.
