#!/usr/bin/env python3
"""Flag ASCII substitutions, script/punctuation defects, register slips, and non-NFC text."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterator


RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "de": (
        (r"\bfuer\b", "für"),
        (r"\bueber", "über…"),
        (r"\bzurueck", "zurück…"),
        (r"\bmuess", "müss…"),
        (r"\bkoenn", "könn…"),
        (r"\bmoech", "möch…"),
        (r"\bschoen", "schön…"),
        (r"\bgrues", "grüß…"),
        (r"\bkoeln\b", "Köln"),
        (r"\bgroess", "größ…"),
        (r"\baender", "änder…"),
        (r"\bpruef", "prüf…"),
        (r"\bgepruef", "geprüf…"),
        (r"\buebersetz", "übersetz…"),
        (r"\boeffn", "öffn…"),
        (r"\bloesch", "lösch…"),
        (r"\bwaehr", "währ…"),
        (r"\bwaer(?:e|en|st|t)\b", "wär…"),
        (r"\bhaett", "hätt…"),
        (r"\bwuerd", "würd…"),
        (r"\bduerf", "dürf…"),
        (r"\berklaer", "erklär…"),
        (r"\bgeklaer", "geklär…"),
        (r"\bnaechst", "nächst…"),
        (r"\bspaet", "spät…"),
        (r"\bfrueh", "früh…"),
        (r"\bwuensch", "wünsch…"),
        (r"\bgueltig", "gültig…"),
        (r"\bzuverlaess", "zuverläss…"),
        (r"\bhaeufig", "häufig…"),
        (r"\bzusaetz", "zusätz…"),
        (r"\bvollstaendig", "vollständig…"),
        (r"\bpersoenlich", "persönlich…"),
        (r"\bnatuerlich", "natürlich…"),
        (r"\bmoeglich", "möglich…"),
        (r"\bnoetig", "nötig…"),
        (r"\baehnlich", "ähnlich…"),
        (r"\bgehoer", "gehör…"),
        (r"\benthaelt", "enthält"),
        (r"\bwaehl", "wähl…"),
        (r"\bveroeffent", "veröffent…"),
        (r"\bunterstuetz", "unterstütz…"),
        (r"\bbestaet", "bestät…"),
        (r"\bergaenz", "ergänz…"),
        (r"\bverfuegbar", "verfügbar…"),
        (r"\beinfueg", "einfüg…"),
        (r"\bhinzufueg", "hinzufüg…"),
        (r"\bschliess", "schließ…"),
        (r"\bausfuehr", "ausführ…"),
    ),
    "sv": (
        (r"\bGoteborg\b", "Göteborg"),
        (r"\bMalmo\b", "Malmö"),
        (r"\bOresund\b", "Öresund"),
        (r"\bsmorgasbord\b", "smörgåsbord"),
        (r"\bAngstrom\b", "Ångström"),
        (r"\bforstar\b", "förstår"),
        (r"\bbehover\b", "behöver"),
        (r"\bmojlig", "möjlig…"),
        (r"\bborja", "börja…"),
        (r"\bfraga", "fråga…"),
        (r"\bsjalv", "själv…"),
        (r"\bhar ar\b", "här är"),
        (r"\bdet ar\b", "det är"),
        (r"\bjag ar\b", "jag är"),
        (r"\bvi ar\b", "vi är"),
        (r"\bdu ar\b", "du är"),
        (r"\bar det\b", "är det"),
        (r"\bfor att\b", "för att"),
        (r"\bfor dig\b", "för dig"),
        (r"\bfor er\b", "för er"),
        (r"\bpa en\b", "på en"),
        (r"\bpa ett\b", "på ett"),
        (r"\bpa den\b", "på den"),
        (r"\bpa det\b", "på det"),
        (r"\bsprak", "språk…"),
        (r"\boppn", "öppn…"),
        (r"\binstallning", "inställning…"),
        (r"\bandring", "ändring…"),
        (r"\btillganglig", "tillgänglig…"),
        (r"\banvandare\b", "användare"),
        (r"\bbehall\b", "behåll"),
        (r"\bforsok\b", "försök"),
        (r"\binnehaller\b", "innehåller"),
    ),
    "es": (
        (r"\bespanol\b", "español"),
        (r"\bsenor", "señor…"),
        (r"\binformacion\b", "información"),
        (r"\btambien\b", "también"),
        (r"\bpagina\b", "página"),
        (r"\bpaginas\b", "páginas"),
        (r"\bnumero\b", "número"),
        (r"\bnumeros\b", "números"),
        (r"\badios\b", "adiós"),
        (r"\bQue\?", "¿Qué?"),
        (r"\bconfiguracion\b", "configuración"),
        (r"\bsesion\b", "sesión"),
        (r"\bcontrasena\b", "contraseña"),
        (r"\bdescripcion\b", "descripción"),
        (r"\baplicacion\b", "aplicación"),
        (r"\bcomunicacion\b", "comunicación"),
        (r"\bactualizacion\b", "actualización"),
        (r"\bnotificacion\b", "notificación"),
        (r"\bverificacion\b", "verificación"),
        (r"\bautenticacion\b", "autenticación"),
        (r"\bconversacion\b", "conversación"),
        (r"\bnavegacion\b", "navegación"),
        (r"\bproteccion\b", "protección"),
        (r"\bseccion\b", "sección"),
        (r"\bopcion\b", "opción"),
        (r"\bversion\b", "versión"),
        (r"\baccion\b", "acción"),
        (r"\bfuncion\b", "función"),
        (r"\bsolucion\b", "solución"),
        (r"\bdireccion\b", "dirección"),
        (r"\bconexion\b", "conexión"),
        (r"\bvalidacion\b", "validación"),
        (r"\beliminacion\b", "eliminación"),
        (r"\bcreacion\b", "creación"),
        (r"\bcodigo\b", "código"),
        (r"\bmetodo\b", "método"),
        (r"\bultimo\b", "último"),
        (r"\bultima\b", "última"),
        (r"\bultimos\b", "últimos"),
        (r"\bunico\b", "único"),
        (r"\bvalido\b", "válido"),
        (r"\binvalido\b", "inválido"),
        (r"\bautomatico\b", "automático"),
        (r"\brapido\b", "rápido"),
        (r"\bpublico\b", "público"),
        (r"\btecnico\b", "técnico"),
        (r"\bpolitica\b", "política"),
        (r"\btelefono\b", "teléfono"),
        (r"\btamano\b", "tamaño"),
        (r"\banadir\b", "añadir"),
        (r"\bdespues\b", "después"),
        (r"\bademas\b", "además"),
        (r"\baqui\b", "aquí"),
        (r"\btodavia\b", "todavía"),
        (r"\bexito\b", "éxito"),
        (r"\bproximo\b", "próximo"),
        (r"\bminimo\b", "mínimo"),
        (r"\bmaximo\b", "máximo"),
    ),
    "fr": (
        (r"\bfrancais\b", "français"),
        (r"\becole\b", "école"),
        (r"\bcreme brulee\b", "crème brûlée"),
        (r"\btres\b", "très"),
        (r"\bdeja\b", "déjà"),
        (r"\betre\b", "être"),
        (r"\bparametres\b", "paramètres"),
        (r"\bparametre\b", "paramètre"),
        (r"\bsecurite\b", "sécurité"),
        (r"\bconfidentialite\b", "confidentialité"),
        (r"\bdonnees\b", "données"),
        (r"\bdonnee\b", "donnée"),
        (r"\breseau\b", "réseau"),
        (r"\breponse\b", "réponse"),
        (r"\breponses\b", "réponses"),
        (r"\breessayer\b", "réessayer"),
        (r"\bverifier\b", "vérifier"),
        (r"\bverification\b", "vérification"),
        (r"\btelecharger\b", "télécharger"),
        (r"\btelechargement\b", "téléchargement"),
        (r"\bselectionner\b", "sélectionner"),
        (r"\bselection\b", "sélection"),
        (r"\bcreer\b", "créer"),
        (r"\bderniere\b", "dernière"),
        (r"\bdernieres\b", "dernières"),
        (r"\bpremiere\b", "première"),
        (r"\bfenetre\b", "fenêtre"),
        (r"\barreter\b", "arrêter"),
        (r"\bgeneral\b", "général"),
        (r"\bgenerale\b", "générale"),
        (r"\bsysteme\b", "système"),
        (r"\bnumero\b", "numéro"),
        (r"\bacces\b", "accès"),
        (r"\bsucces\b", "succès"),
        (r"\bechec\b", "échec"),
        (r"\belement\b", "élément"),
        (r"\belements\b", "éléments"),
        (r"\betape\b", "étape"),
        (r"\betapes\b", "étapes"),
        (r"\bmethode\b", "méthode"),
        (r"\bediteur\b", "éditeur"),
        (r"\bdeconnexion\b", "déconnexion"),
        (r"\bdemarrer\b", "démarrer"),
        (r"\bdesactiver\b", "désactiver"),
        (r"\bdelai\b", "délai"),
        (r"\bdetail\b", "détail"),
        (r"\bdetails\b", "détails"),
        (r"\bdifferent", "différent…"),
        (r"\bimmediatement\b", "immédiatement"),
        (r"\begalement\b", "également"),
        (r"\bnecessaire\b", "nécessaire"),
        (r"\bdisponibilite\b", "disponibilité"),
        (r"\bactivite\b", "activité"),
        (r"\bidentite\b", "identité"),
        (r"\bqualite\b", "qualité"),
        (r"\bevenement\b", "événement"),
        (r"\bbientot\b", "bientôt"),
        (r"\bplutot\b", "plutôt"),
        (r"\bdefaut\b", "défaut"),
        (r"\bpreference\b", "préférence"),
        (r"\bpreferences\b", "préférences"),
    ),
    "pt": (
        (r"\bSao Paulo\b", "São Paulo"),
        (r"\bcoracao\b", "coração"),
        (r"\bportugues\b", "português"),
        (r"\bvoce\b", "você"),
        (r"\bnao\b", "não"),
        (r"\bconfiguracao\b", "configuração"),
        (r"\bconfiguracoes\b", "configurações"),
        (r"\bsessao\b", "sessão"),
        (r"\bsessoes\b", "sessões"),
        (r"\binformacao\b", "informação"),
        (r"\binformacoes\b", "informações"),
        (r"\bnotificacao\b", "notificação"),
        (r"\bnotificacoes\b", "notificações"),
        (r"\bautenticacao\b", "autenticação"),
        (r"\bverificacao\b", "verificação"),
        (r"\batualizacao\b", "atualização"),
        (r"\bconexao\b", "conexão"),
        (r"\bopcao\b", "opção"),
        (r"\bopcoes\b", "opções"),
        (r"\bversao\b", "versão"),
        (r"\bacao\b", "ação"),
        (r"\bacoes\b", "ações"),
        (r"\bfuncao\b", "função"),
        (r"\bsolucao\b", "solução"),
        (r"\bseguranca\b", "segurança"),
        (r"\bcodigo\b", "código"),
        (r"\bpagina\b", "página"),
        (r"\bnumero\b", "número"),
        (r"\bhistorico\b", "histórico"),
        (r"\bautomatico\b", "automático"),
        (r"\btambem\b", "também"),
        (r"\bdisponivel\b", "disponível"),
        (r"\bobrigatorio\b", "obrigatório"),
        (r"\busuario\b", "usuário"),
        (r"\busuarios\b", "usuários"),
        (r"\bendereco\b", "endereço"),
        (r"\bconteudo\b", "conteúdo"),
        (r"\bconcluido\b", "concluído"),
        (r"\bproximo\b", "próximo"),
        (r"\bultimo\b", "último"),
        (r"\bunico\b", "único"),
        (r"\bvalido\b", "válido"),
        (r"\binvalido\b", "inválido"),
        (r"\bpadrao\b", "padrão"),
        (r"\bbotao\b", "botão"),
        (r"\bbotoes\b", "botões"),
        (r"\bentao\b", "então"),
    ),
    "it": (
        (r"\bperche\b", "perché"),
        (r"\bcitta\b", "città"),
        (r"\bpiu\b", "più"),
        (r"\bcosi\b", "così"),
        (r"\bgia\b", "già"),
        (r"\bpuo\b", "può"),
        (r"\bcio\b", "ciò"),
        (r"\bpercio\b", "perciò"),
        (r"\baffinche\b", "affinché"),
        (r"\bfinche\b", "finché"),
        (r"\bpoiche\b", "poiché"),
        (r"\bbenche\b", "benché"),
        (r"\battivita\b", "attività"),
        (r"\bmodalita\b", "modalità"),
        (r"\bqualita\b", "qualità"),
        (r"\bvelocita\b", "velocità"),
        (r"\bidentita\b", "identità"),
        (r"\bdisponibilita\b", "disponibilità"),
        (r"\bfunzionalita\b", "funzionalità"),
        (r"\bpriorita\b", "priorità"),
        (r"\bproprieta\b", "proprietà"),
        (r"\bcapacita\b", "capacità"),
        (r"\bcompatibilita\b", "compatibilità"),
        (r"\bresponsabilita\b", "responsabilità"),
        (r"\bvisibilita\b", "visibilità"),
        (r"\bsocieta\b", "società"),
        (r"\bnovita\b", "novità"),
        (r"\bpossibilita\b", "possibilità"),
        (r"\blunedi\b", "lunedì"),
        (r"\bmartedi\b", "martedì"),
        (r"\bmercoledi\b", "mercoledì"),
        (r"\bgiovedi\b", "giovedì"),
        (r"\bvenerdi\b", "venerdì"),
    ),
    "da": (
        (r"\bKobenhavn\b", "København"),
        (r"\bvaer", "vær…"),
        (r"\bsprogforstaelse\b", "sprogforståelse"),
        (r"\baendring", "ændring…"),
        (r"\baendre", "ændre…"),
        (r"\baabn", "åbn…"),
        (r"\bsogning\b", "søgning"),
        (r"\bsporgsmal\b", "spørgsmål"),
        (r"\bproev", "prøv…"),
        (r"\bnaeste\b", "næste"),
        (r"\bvaelg", "vælg…"),
        (r"\bvaerktoj", "værktøj…"),
        (r"\btilfoj", "tilføj…"),
        (r"\boensker\b", "ønsker"),
        (r"\budfoer", "udfør…"),
        (r"\btilgaengelig", "tilgængelig…"),
    ),
    "no": (
        (r"\bvaer", "vær…"),
        (r"\bforsta", "forstå…"),
        (r"\bsporsmal\b", "spørsmål"),
        (r"\bapne\b", "åpne"),
        (r"\bsoke\b", "søke"),
        (r"\bprove\b", "prøve"),
        (r"\bverktoy\b", "verktøy"),
    ),
    "is": (
        (r"\bReykjavik\b", "Reykjavík"),
        (r"\bThingvellir\b", "Þingvellir"),
        (r"\bislenska\b", "íslenska"),
    ),
    "cs": (
        (r"\bcestina\b", "čeština"),
        (r"\bcesk", "česk…"),
        (r"\bprilis\b", "příliš"),
        (r"\bDvorak\b", "Dvořák"),
        (r"\bdekuji\b", "děkuji"),
        (r"\bmesto\b", "město"),
        (r"\bnastaveni\b", "nastavení"),
        (r"\bulozeni\b", "uložení"),
        (r"\bpripojeni\b", "připojení"),
        (r"\bprihlaseni\b", "přihlášení"),
        (r"\bodhlaseni\b", "odhlášení"),
        (r"\buzivatel", "uživatel…"),
        (r"\bzprava\b", "zpráva"),
        (r"\bzpravy\b", "zprávy"),
        (r"\bsoukromi\b", "soukromí"),
        (r"\bzabezpeceni\b", "zabezpečení"),
        (r"\bopravneni\b", "oprávnění"),
        (r"\bvyhledavani\b", "vyhledávání"),
        (r"\bdokonceno\b", "dokončeno"),
        (r"\bzrusit\b", "zrušit"),
        (r"\botevrit\b", "otevřít"),
        (r"\bzavrit\b", "zavřít"),
        (r"\bvytvorit\b", "vytvořit"),
        (r"\bpokracovat\b", "pokračovat"),
        (r"\bpouzit\b", "použít"),
        (r"\bnacitani\b", "načítání"),
        (r"\bpreklad", "překlad…"),
        (r"\bsluzba\b", "služba"),
        (r"\bsluzby\b", "služby"),
        (r"\botazka\b", "otázka"),
        (r"\bodpoved\b", "odpověď"),
        (r"\bchybi\b", "chybí"),
        (r"\bucet\b", "účet"),
        (r"\buctu\b", "účtu"),
        (r"\bslozka\b", "složka"),
        (r"\buloha\b", "úloha"),
        (r"\bulohy\b", "úlohy"),
        (r"\brozsireni\b", "rozšíření"),
    ),
    "sk": (
        (r"\bslovencina\b", "slovenčina"),
        (r"\bdakujem\b", "ďakujem"),
        (r"\bprihlasenie\b", "prihlásenie"),
        (r"\bodhlasenie\b", "odhlásenie"),
        (r"\bpouzivatel", "používateľ…"),
        (r"\bsprava\b", "správa"),
        (r"\bspravy\b", "správy"),
        (r"\bsukromie\b", "súkromie"),
        (r"\bzabezpecenie\b", "zabezpečenie"),
        (r"\bopravnenie\b", "oprávnenie"),
        (r"\bvyhladavanie\b", "vyhľadávanie"),
        (r"\bdokoncene\b", "dokončené"),
        (r"\bzrusit\b", "zrušiť"),
        (r"\botvorit\b", "otvoriť"),
        (r"\bzatvorit\b", "zatvoriť"),
        (r"\bvytvorit\b", "vytvoriť"),
        (r"\bpokracovat\b", "pokračovať"),
        (r"\bpouzit\b", "použiť"),
        (r"\botazka\b", "otázka"),
        (r"\bodpoved\b", "odpoveď"),
        (r"\bucet\b", "účet"),
        (r"\buloha\b", "úloha"),
        (r"\bulohy\b", "úlohy"),
        (r"\brozsirenie\b", "rozšírenie"),
        (r"\bhladat\b", "hľadať"),
        (r"\bspat\b", "späť"),
    ),
    "pl": (
        (r"\bLodz\b", "Łódź"),
        (r"\bjezyk\b", "język"),
        (r"\bdziekuje\b", "dziękuję"),
        (r"\bzolty\b", "żółty"),
        (r"\bpolaczenie\b", "połączenie"),
        (r"\bpolaczenia\b", "połączenia"),
        (r"\buzytkownik", "użytkownik…"),
        (r"\bwiadomosc\b", "wiadomość"),
        (r"\bwiadomosci\b", "wiadomości"),
        (r"\bprywatnosc\b", "prywatność"),
        (r"\bbezpieczenstwo\b", "bezpieczeństwo"),
        (r"\bzakonczono\b", "zakończono"),
        (r"\botworz\b", "otwórz"),
        (r"\busun\b", "usuń"),
        (r"\butworz\b", "utwórz"),
        (r"\buzyj\b", "użyj"),
        (r"\bladowanie\b", "ładowanie"),
        (r"\btlumaczenie\b", "tłumaczenie"),
        (r"\bblad\b", "błąd"),
        (r"\bbledy\b", "błędy"),
        (r"\bhaslo\b", "hasło"),
        (r"\bwyjscie\b", "wyjście"),
        (r"\bwejscie\b", "wejście"),
        (r"\bwroc\b", "wróć"),
        (r"\bzapisac\b", "zapisać"),
        (r"\bszczegoly\b", "szczegóły"),
        (r"\bogolne\b", "ogólne"),
        (r"\bwiecej\b", "więcej"),
        (r"\bpozniej\b", "później"),
        (r"\bsprobuj\b", "spróbuj"),
        (r"\bwlacz\b", "włącz"),
        (r"\bwylacz\b", "wyłącz"),
        (r"\bmozna\b", "można"),
        (r"\brozpoczac\b", "rozpocząć"),
    ),
    "hu": (
        (r"\bMagyarorszag\b", "Magyarország"),
        (r"\bkoszonom\b", "köszönöm"),
        (r"\borom\b", "öröm"),
        (r"\bbeallitas", "beállítás…"),
        (r"\bmentes", "mentés…"),
        (r"\btorles", "törlés…"),
        (r"\bkereses", "keresés…"),
        (r"\bbezaras\b", "bezárás"),
        (r"\bmegnyitas\b", "megnyitás"),
        (r"\bfelhasznalo", "felhasználó…"),
        (r"\buzenet", "üzenet…"),
        (r"\badatvedelem\b", "adatvédelem"),
        (r"\bbiztonsag", "biztonság…"),
        (r"\bengedely", "engedély…"),
        (r"\bfrissites", "frissítés…"),
        (r"\bletoltes", "letöltés…"),
        (r"\bfeltoltes", "feltöltés…"),
        (r"\bbejelentkezes\b", "bejelentkezés"),
        (r"\bkijelentkezes\b", "kijelentkezés"),
        (r"\bjelszo\b", "jelszó"),
        (r"\bfiok", "fiók…"),
        (r"\belozmeny", "előzmény…"),
        (r"\bvalasz", "válasz…"),
        (r"\bkerdes", "kérdés…"),
        (r"\bmegse\b", "mégse"),
        (r"\bfolytatas\b", "folytatás"),
        (r"\bbefejezes\b", "befejezés"),
        (r"\bkesz\b", "kész"),
        (r"\bujra\b", "újra"),
        (r"\btobb\b", "több"),
        (r"\bkuldes\b", "küldés"),
        (r"\baltalanos\b", "általános"),
    ),
    "ro": (
        (r"\bromana\b", "română"),
        (r"\bBucuresti\b", "București"),
        (r"\bmultumesc\b", "mulțumesc"),
        (r"\btara\b", "țară"),
        (r"\bsetari\b", "setări"),
        (r"\bsalvati\b", "salvați"),
        (r"\bsterge", "șterge…"),
        (r"\bcautare\b", "căutare"),
        (r"\binchide", "închide…"),
        (r"\binapoi\b", "înapoi"),
        (r"\binainte\b", "înainte"),
        (r"\bincepe", "începe…"),
        (r"\bincarca", "încarcă…"),
        (r"\bincercati\b", "încercați"),
        (r"\bconfidentialitate\b", "confidențialitate"),
        (r"\bnotificari\b", "notificări"),
        (r"\bactualizari\b", "actualizări"),
        (r"\bdescarca\b", "descarcă"),
        (r"\bconectati\b", "conectați"),
        (r"\bdeconectati\b", "deconectați"),
        (r"\bintrebare\b", "întrebare"),
        (r"\braspuns\b", "răspuns"),
        (r"\binformatii\b", "informații"),
        (r"\boptiuni\b", "opțiuni"),
        (r"\bmodificari\b", "modificări"),
        (r"\bverificati\b", "verificați"),
        (r"\breincercati\b", "reîncercați"),
        (r"\bfara\b", "fără"),
        (r"\bcatre\b", "către"),
    ),
    "tr": (
        (r"\bIstanbul\b", "İstanbul"),
        (r"\bTurkce\b", "Türkçe"),
        (r"\btesekkur", "teşekkür…"),
        (r"\bgorusuruz\b", "görüşürüz"),
    ),
    "hr": (
        (r"\bDorde\b", "Đorđe"),
        (r"\bvec\b", "već"),
        (r"\bcovjek\b", "čovjek"),
        (r"\bucitavanje\b", "učitavanje"),
        (r"\bpretrazivanje\b", "pretraživanje"),
        (r"\bazuriranje\b", "ažuriranje"),
        (r"\bzavrseno\b", "završeno"),
        (r"\bpokusaj", "pokušaj…"),
        (r"\bgreska\b", "greška"),
        (r"\bgreske\b", "greške"),
        (r"\brjesenje\b", "rješenje"),
        (r"\bkorisnicki", "korisnički…"),
        (r"\bdopustenje\b", "dopuštenje"),
        (r"\bpocetak\b", "početak"),
        (r"\bsljedece\b", "sljedeće"),
        (r"\bsacuvaj\b", "sačuvaj"),
        (r"\bizbrisi\b", "izbriši"),
        (r"\bvise\b", "više"),
        (r"\bmoze", "može…"),
        (r"\bzelite\b", "želite"),
        (r"\bkljuc", "ključ…"),
        (r"\bracun", "račun…"),
    ),
    "bs": (
        (r"\bDorde\b", "Đorđe"),
        (r"\bvec\b", "već"),
        (r"\bcovjek\b", "čovjek"),
        (r"\bgreska\b", "greška"),
        (r"\bpocetak\b", "početak"),
        (r"\bvise\b", "više"),
        (r"\bracun", "račun…"),
    ),
    "sr": (
        (r"\bDorde\b", "Đorđe"),
        (r"\bvec\b", "već"),
        (r"\bcovek\b", "čovek"),
        (r"\bgreska\b", "greška"),
        (r"\bpocetak\b", "početak"),
        (r"\bvise\b", "više"),
        (r"\bracun", "račun…"),
    ),
    "sl": (
        (r"\bslovenscina\b", "slovenščina"),
        (r"\bzivjo\b", "živjo"),
        (r"\bzakljuceno\b", "zaključeno"),
        (r"\bresitev\b", "rešitev"),
        (r"\bsporo[c]ilo\b", "sporočilo"),
        (r"\bsporocila\b", "sporočila"),
        (r"\buporabniski", "uporabniški…"),
        (r"\bzacetek\b", "začetek"),
        (r"\bizbrisi\b", "izbriši"),
        (r"\bvec\b", "več"),
        (r"\bzelite\b", "želite"),
        (r"\bkljuc", "ključ…"),
        (r"\bracun", "račun…"),
        (r"\bvprasanje\b", "vprašanje"),
        (r"\bkoncaj\b", "končaj"),
        (r"\bzacni\b", "začni"),
    ),
    "nl": (
        (r"\bgeinteresseerd\b", "geïnteresseerd"),
        (r"\bcoordinatie\b", "coördinatie"),
        (r"\bcoordineren\b", "coördineren"),
        (r"\bgeinstalleerd\b", "geïnstalleerd"),
        (r"\bgeimporteerd\b", "geïmporteerd"),
        (r"\bgeintegreerd\b", "geïntegreerd"),
        (r"\bgeinformeerd\b", "geïnformeerd"),
        (r"\bgeinitialiseerd\b", "geïnitialiseerd"),
        (r"\bbeeindigen\b", "beëindigen"),
        (r"\bbeeindigd\b", "beëindigd"),
        (r"\bdefinieren\b", "definiëren"),
        (r"\bkopieren\b", "kopiëren"),
        (r"\bverifieren\b", "verifiëren"),
        (r"\bcreeren\b", "creëren"),
        (r"\bideeen\b", "ideeën"),
        (r"\bfinanciele\b", "financiële"),
        (r"\bofficiele\b", "officiële"),
        (r"\bessentiele\b", "essentiële"),
        (r"\bpotentiele\b", "potentiële"),
        (r"\bclienten\b", "cliënten"),
        (r"\bbelgie\b", "België"),
        (r"\bazie\b", "Azië"),
    ),
    "fi": (
        (r"\bhyvaa\b", "hyvää"),
        (r"\bpaiva\b", "päivä"),
        (r"\bkayttaja", "käyttäjä…"),
        (r"\bkaytta", "käyttä…"),
        (r"\bnayta", "näytä…"),
        (r"\bnaytto", "näyttö…"),
        (r"\blisaa", "lisää…"),
        (r"\bpaivita", "päivitä…"),
        (r"\bpaivitys\b", "päivitys"),
        (r"\blaheta", "lähetä…"),
        (r"\btyokalu", "työkalu…"),
        (r"\bsisalto", "sisältö…"),
        (r"\bmaarita", "määritä…"),
        (r"\byritaa\b", "yrittää"),
        (r"\btehtava", "tehtävä…"),
        (r"\bjarjestelma", "järjestelmä…"),
        (r"\bsailyta", "säilytä…"),
        (r"\bpaattyi\b", "päättyi"),
        (r"\bloydy\b", "löydy"),
    ),
    "et": (
        (r"\bTonu\b", "Tõnu"),
        (r"\bvoimalik\b", "võimalik"),
        (r"\blopetatud\b", "lõpetatud"),
        (r"\bsonum", "sõnum…"),
        (r"\boigused\b", "õigused"),
        (r"\bjargmine\b", "järgmine"),
        (r"\bkusimus", "küsimus…"),
        (r"\btooriist", "tööriist…"),
        (r"\bvotmed\b", "võtmed"),
        (r"\bvoti\b", "võti"),
        (r"\blopeta", "lõpeta…"),
        (r"\bjatka", "jätka…"),
        (r"\bvalja", "välja…"),
        (r"\bpohjus", "põhjus…"),
        (r"\bulesanne\b", "ülesanne"),
        (r"\bulesanded\b", "ülesanded"),
    ),
    "lv": (
        (r"\bRiga\b", "Rīga"),
        (r"\blatviesu\b", "latviešu"),
        (r"\biestatijumi\b", "iestatījumi"),
        (r"\bsaglabat\b", "saglabāt"),
        (r"\bdzest\b", "dzēst"),
        (r"\bmeklet\b", "meklēt"),
        (r"\baizvert\b", "aizvērt"),
        (r"\batvert\b", "atvērt"),
        (r"\blietotajs\b", "lietotājs"),
        (r"\bzinojums\b", "ziņojums"),
        (r"\bzinojumi\b", "ziņojumi"),
        (r"\bprivatums\b", "privātums"),
        (r"\bdrosiba\b", "drošība"),
        (r"\batlauja\b", "atļauja"),
        (r"\batlaujas\b", "atļaujas"),
        (r"\batjauninajums\b", "atjauninājums"),
        (r"\blejupladet\b", "lejupielādēt"),
        (r"\bpieslegties\b", "pieslēgties"),
        (r"\batslegties\b", "atslēgties"),
        (r"\bjautajums\b", "jautājums"),
        (r"\bkluda\b", "kļūda"),
        (r"\bkludas\b", "kļūdas"),
        (r"\bturpinat\b", "turpināt"),
        (r"\bsakums\b", "sākums"),
        (r"\bnakamais\b", "nākamais"),
        (r"\batpakal\b", "atpakaļ"),
        (r"\bvesture\b", "vēsture"),
        (r"\bmeginat\b", "mēģināt"),
    ),
    "lt": (
        (r"\blietuviu\b", "lietuvių"),
        (r"\baciu\b", "ačiū"),
        (r"\bissaugoti\b", "išsaugoti"),
        (r"\bistrinti\b", "ištrinti"),
        (r"\bieskoti\b", "ieškoti"),
        (r"\buzdaryti\b", "uždaryti"),
        (r"\bpranesimas\b", "pranešimas"),
        (r"\bpranesimai\b", "pranešimai"),
        (r"\batsisiusti\b", "atsisiųsti"),
        (r"\btesti\b", "tęsti"),
        (r"\batsaukti\b", "atšaukti"),
        (r"\bpradzia\b", "pradžia"),
        (r"\buzduotis\b", "užduotis"),
        (r"\buzduotys\b", "užduotys"),
        (r"\birasas\b", "įrašas"),
        (r"\birasai\b", "įrašai"),
        (r"\bsiusti\b", "siųsti"),
        (r"\bgrizti\b", "grįžti"),
    ),
    "vi": (
        (r"\bTieng Viet\b", "Tiếng Việt"),
        (r"\bcam on\b", "cảm ơn"),
        (r"\bViet Nam\b", "Việt Nam"),
    ),
    "ca": (
        (r"\bcatala\b", "català"),
        (r"\bcollegi\b", "col·legi"),
        (r"\bconfiguracio\b", "configuració"),
        (r"\binformacio\b", "informació"),
        (r"\bpagina\b", "pàgina"),
        (r"\bsessio\b", "sessió"),
    ),
    "ga": (
        (r"\bSlainte\b", "Sláinte"),
        (r"\bfailte\b", "fáilte"),
        (r"\bsabhail\b", "sábháil"),
        (r"\bdun\b", "dún"),
        (r"\busaideoir\b", "úsáideoir"),
        (r"\bpriobhaideachas\b", "príobháideachas"),
        (r"\bslandail\b", "slándáil"),
        (r"\bnuashonru\b", "nuashonrú"),
        (r"\biosluchtaigh\b", "íosluchtaigh"),
        (r"\blogail\b", "logáil"),
        (r"\bearraid\b", "earráid"),
        (r"\bearraidi\b", "earráidí"),
        (r"\bseisiun\b", "seisiún"),
    ),
    "mt": (
        (r"\bghaliex\b", "għaliex"),
        (r"\bghazla\b", "għażla"),
        (r"\bghazliet\b", "għażliet"),
        (r"\bghal\b", "għal"),
        (r"\bghall\b", "għall"),
        (r"\bghandu\b", "għandu"),
        (r"\bghandek\b", "għandek"),
        (r"\bghalaq\b", "għalaq"),
        (r"\bghajnuna\b", "għajnuna"),
        (r"\bhassar\b", "ħassar"),
        (r"\bhadd\b", "ħadd"),
        (r"\bhaga\b", "ħaġa"),
        (r"\bhin\b", "ħin"),
        (r"\bizda\b", "iżda"),
        (r"\bzball\b", "żball"),
        (r"\bzbalji\b", "żbalji"),
        (r"\bzied\b", "żied"),
        (r"\bzomm\b", "żomm"),
        (r"\bcempel\b", "ċempel"),
        (r"\bcavetta\b", "ċavetta"),
        (r"\bcwievet\b", "ċwievet"),
        (r"\bmessagg\b", "messaġġ"),
        (r"\bsigurta\b", "sigurtà"),
        (r"\biftah\b", "iftaħ"),
        (r"\baghlaq\b", "agħlaq"),
        (r"\bikkancella\b", "ikkanċella"),
    ),
    "sq": (
        (r"\bShqiperi\b", "Shqipëri"),
    ),
}

LANGUAGE_MARKERS: dict[str, tuple[str, ...]] = {
    "de": (" der ", " die ", " das ", " und ", " ist ", " nicht ", " ich ", " wir ", " mit "),
    "sv": (" den ", " det ", " och ", " att ", " är ", " inte ", " jag ", " vi ", " med "),
    "es": (" el ", " la ", " los ", " las ", " que ", " una ", " con ", " para "),
    "fr": (" le ", " la ", " les ", " des ", " est ", " une ", " avec ", " pour "),
    "pt": (" o ", " os ", " uma ", " que ", " com ", " para ", " não "),
    "it": (" il ", " lo ", " gli ", " che ", " una ", " con ", " per "),
    "da": (" den ", " det ", " og ", " ikke ", " jeg ", " med ", " til "),
    "no": (" den ", " det ", " og ", " ikke ", " jeg ", " med ", " til "),
    "is": (" og ", " ekki ", " ég ", " með ", " til ", " sem "),
    "cs": (" ten ", " tato ", " a ", " že ", " není ", " jsem ", " pro "),
    "sk": (" ten ", " táto ", " a ", " že ", " nie ", " som ", " pre "),
    "pl": (" ten ", " ta ", " i ", " że ", " nie ", " jest ", " dla "),
    "hu": (" az ", " egy ", " és ", " nem ", " van ", " hogy "),
    "ro": (" un ", " o ", " și ", " nu ", " este ", " pentru "),
    "tr": (" bu ", " bir ", " ve ", " değil ", " için ", " ile "),
    "hr": (" ovaj ", " jedna ", " i ", " nije ", " za ", " sa "),
    "bs": (" ovaj ", " jedna ", " i ", " nije ", " za ", " sa "),
    "sr": (" ovaj ", " jedna ", " i ", " nije ", " za ", " sa "),
    "sl": (" ta ", " ena ", " in ", " ni ", " za ", " je "),
    "nl": (" de ", " het ", " een ", " en ", " niet ", " voor "),
    "fi": (" tämä ", " yksi ", " ja ", " ei ", " on ", " varten "),
    "et": (" see ", " üks ", " ja ", " ei ", " on ", " jaoks "),
    "lv": (" tas ", " viena ", " un ", " nav ", " ir ", " par "),
    "lt": (" tai ", " viena ", " ir ", " nėra ", " yra ", " už "),
    "vi": (" một ", " và ", " không ", " là ", " cho ", " của "),
    "ca": (" el ", " la ", " els ", " una ", " amb ", " per "),
    "ga": (" an ", " na ", " agus ", " ní ", " tá ", " le "),
    "mt": (" il ", " u ", " mhux ", " huwa ", " għal "),
    "sq": (" ky ", " një ", " dhe ", " nuk ", " është ", " për "),
}

NON_LATIN_SCRIPT_RANGES: dict[str, tuple[str, tuple[tuple[int, int], ...], float]] = {
    "el": ("Greek", ((0x0370, 0x03FF), (0x1F00, 0x1FFF)), 0.65),
    "bg": ("Cyrillic", ((0x0400, 0x052F),), 0.65),
    "ru": ("Cyrillic", ((0x0400, 0x052F),), 0.65),
    "uk": ("Cyrillic", ((0x0400, 0x052F),), 0.65),
    "mk": ("Cyrillic", ((0x0400, 0x052F),), 0.65),
    "ja": ("Japanese", ((0x3040, 0x30FF), (0x3400, 0x9FFF)), 0.40),
    "zh": ("Han", ((0x3400, 0x4DBF), (0x4E00, 0x9FFF)), 0.45),
    "ko": ("Hangul", ((0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F)), 0.55),
    "ar": ("Arabic", ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF)), 0.65),
    "fa": ("Arabic", ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF)), 0.65),
    "ur": ("Arabic", ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF)), 0.65),
    "he": ("Hebrew", ((0x0590, 0x05FF),), 0.65),
}

_RO_CEDILLA_MAP = {"\u015e": "\u0218", "\u015f": "\u0219", "\u0162": "\u021a", "\u0163": "\u021b"}
_RO_CEDILLA_RE = re.compile("[\u015e\u015f\u0162\u0163]")
_JA_CHAR_RE = r"[\u3040-\u30ff\u3400-\u9fff]"
_JA_ASCII_PUNCT_RE = re.compile(rf"(?<={_JA_CHAR_RE})[,.!?](?=\s|$|{_JA_CHAR_RE})")


def _load_register_guard():
    path = Path(__file__).with_name("register_guard.py")
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("blun_register_guard", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def mask_technical_text(text: str) -> str:
    """Mask common technical spans while retaining line positions."""
    patterns = (
        r"```.*?```",
        r"`[^`\n]+`",
        r"https?://\S+",
        r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b",
        r"\{\{[^{}]+\}\}|\$\{[^{}]+\}|\{[A-Za-z_][\w.-]*\}",
    )
    masked = text
    for pattern in patterns:
        masked = re.sub(
            pattern,
            lambda match: "".join("\n" if char == "\n" else " " for char in match.group(0)),
            masked,
            flags=re.DOTALL,
        )
    return masked


def detect_languages(text: str) -> tuple[str, ...]:
    padded = f" {text.casefold()} "
    scores = {
        language: sum(padded.count(marker) for marker in markers)
        for language, markers in LANGUAGE_MARKERS.items()
    }
    best = max(scores.values(), default=0)
    if best == 0:
        return ()
    return tuple(language for language, score in scores.items() if score == best)


def iter_orthography_findings(
    text: str,
    languages: tuple[str, ...],
    explicit_language: str | None = None,
    *,
    include_script_check: bool = True,
) -> Iterator[tuple[int, str, str, str]]:
    """Yield unambiguous blocking orthography defects (Romanian cedilla, non-Latin script)."""
    if "ro" in languages:
        for match in _RO_CEDILLA_RE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            bad = match.group(0)
            yield line, "ro", bad, f"{_RO_CEDILLA_MAP[bad]} (comma-below, not cedilla)"

    if include_script_check and explicit_language and explicit_language in NON_LATIN_SCRIPT_RANGES:
        script_name, ranges, threshold = NON_LATIN_SCRIPT_RANGES[explicit_language]
        letters = [ch for ch in text if unicodedata.category(ch).startswith("L")]
        if letters:
            matching = sum(
                any(lo <= ord(ch) <= hi for lo, hi in ranges)
                for ch in letters
            )
            ratio = matching / len(letters)
            if ratio < threshold:
                yield (
                    1,
                    explicit_language,
                    f"{ratio:.0%} {script_name}",
                    f"native {script_name} script (>= {threshold:.0%})",
                )


def iter_advisory_orthography_findings(
    text: str,
    explicit_language: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield advisory punctuation signals (Spanish opening ¿¡, Japanese ASCII punctuation).

    Advisory by default until validated against real corpora; callers opt into
    blocking explicitly via strict_orthography / --strict-orthography.
    """
    if explicit_language == "es":
        for match in re.finditer(r"(?:^|\n\s*\n)([\s\S]*?)(?=\n\s*\n|\Z)", text):
            paragraph = match.group(1)
            if not any(ch.isalpha() for ch in paragraph):
                continue
            start_line = text.count("\n", 0, match.start(1)) + 1
            if "?" in paragraph and "¿" not in paragraph:
                q_line = start_line + paragraph.count("\n", 0, paragraph.index("?"))
                yield {
                    "code": "spanish-opening-question-mark",
                    "language": "es",
                    "line": q_line,
                    "matched": "?",
                    "suggestion": "¿…? (missing opening Spanish question mark)",
                    "message": "Spanish '?' without opening '¿' in the same paragraph.",
                }
            if "!" in paragraph and "¡" not in paragraph:
                e_line = start_line + paragraph.count("\n", 0, paragraph.index("!"))
                yield {
                    "code": "spanish-opening-exclamation-mark",
                    "language": "es",
                    "line": e_line,
                    "matched": "!",
                    "suggestion": "¡…! (missing opening Spanish exclamation mark)",
                    "message": "Spanish '!' without opening '¡' in the same paragraph.",
                }

    if explicit_language == "ja":
        for match in _JA_ASCII_PUNCT_RE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            yield {
                "code": "japanese-ascii-punctuation",
                "language": "ja",
                "line": line,
                "matched": match.group(0),
                "suggestion": "full-width Japanese punctuation (。、？！)",
                "message": (
                    f"ASCII punctuation {match.group(0)!r} after Japanese text; "
                    "check full-width Japanese punctuation (。、？！)."
                ),
            }


_SWISS_GERMAN_ESZETT_EXEMPT = frozenset({r"\bschliess"})


def _is_swiss_german_locale(raw_language: str | None) -> bool:
    if not raw_language:
        return False
    parts = [part for part in raw_language.casefold().replace("_", "-").split("-") if part]
    return bool(parts) and parts[0] == "de" and any(part in {"ch", "li"} for part in parts[1:])


def iter_findings(
    text: str,
    languages: tuple[str, ...],
    *,
    explicit_language: str | None = None,
    include_script_check: bool = True,
    raw_language: str | None = None,
) -> Iterator[tuple[int, str, str, str]]:
    swiss_german = _is_swiss_german_locale(raw_language)
    for language in languages:
        for pattern, suggestion in RULES.get(language, ()):
            if language == "de" and swiss_german and pattern in _SWISS_GERMAN_ESZETT_EXEMPT:
                continue
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                line = text.count("\n", 0, match.start()) + 1
                yield line, language, match.group(0), suggestion
    yield from iter_orthography_findings(
        text,
        languages,
        explicit_language=explicit_language,
        include_script_check=include_script_check,
    )


def iter_json_target_strings(value: Any, path: str = "$") -> Iterator[tuple[str, str]]:
    """Yield (json_path, text) for localized target strings in JSON catalogs.

    Supports flat/nested string maps as well as {key: {"source": ..., "target": ...}}
    review bundles (checking only "target" when paired with "source").
    """
    if isinstance(value, dict):
        if "target" in value and "source" in value and isinstance(value["target"], str):
            yield f"{path}.target", value["target"]
            return
        for key, child in value.items():
            yield from iter_json_target_strings(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from iter_json_target_strings(child, f"{path}[{index}]")
    elif isinstance(value, str):
        yield path, value


def check_text(
    text: str,
    language: str,
    label: str,
    *,
    register: str | None = None,
    strict_register: bool = False,
    strict_orthography: bool = False,
) -> tuple[int, list[str]]:
    status = 0
    messages: list[str] = []
    if text != unicodedata.normalize("NFC", text):
        messages.append(f"{label}: Unicode text is not NFC-normalized")
        status = 1

    prose = mask_technical_text(text)
    normalized_language = language.casefold().split("-", 1)[0].split("_", 1)[0]
    explicit_language: str | None = None
    if language == "auto":
        languages = detect_languages(prose)
    elif language == "all":
        languages = tuple(RULES)
    elif normalized_language in RULES:
        languages = (normalized_language,)
        explicit_language = normalized_language
    elif normalized_language in NON_LATIN_SCRIPT_RANGES:
        languages = ()
        explicit_language = normalized_language
    else:
        languages = ()
        messages.append(
            f"{label}: no deterministic diacritics rules for {language!r}; "
            "Unicode NFC passed, but the native-orthography review is still required."
        )

    for line, code, found, suggestion in iter_findings(
        prose,
        languages,
        explicit_language=explicit_language,
        raw_language=language,
    ):
        messages.append(f"{label}:{line}: [{code}] {found!r} -> check {suggestion!r}")
        status = 1

    for finding in iter_advisory_orthography_findings(
        prose, explicit_language=explicit_language
    ):
        prefix = "" if strict_orthography else "advisory:"
        messages.append(
            f"{label}:{finding['line']}: [{prefix}{finding['language']}] "
            f"{finding['matched']!r} -> check {finding['suggestion']!r}"
        )
        if strict_orthography:
            status = 1

    if register:
        reg_mod = _load_register_guard()
        if reg_mod is None:
            messages.append(f"{label}: register guard module is unavailable")
            if strict_register:
                status = 1
        else:
            for finding in reg_mod.check_register(text, register):
                line_suffix = f":{finding['line']}" if finding.get("line") else ""
                prefix = "" if strict_register else "advisory:"
                messages.append(
                    f"{label}{line_suffix}: [{prefix}{finding['code']}] {finding['message']}"
                )
                if strict_register:
                    status = 1

    return status, messages


def check_file(
    path: Path,
    language: str,
    *,
    json_mode: bool = False,
    register: str | None = None,
    strict_register: bool = False,
    strict_orthography: bool = False,
) -> int:
    try:
        if str(path) == "-":
            text = sys.stdin.read()
            label = "<stdin>"
        else:
            text = path.read_text(encoding="utf-8")
            label = str(path)
    except UnicodeDecodeError:
        print(f"{path}: not valid UTF-8", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"{path}: {error}", file=sys.stderr)
        return 1

    use_json = json_mode or (str(path) != "-" and path.suffix.casefold() == ".json")
    if use_json:
        try:
            parsed = json.loads(text.lstrip("\ufeff"))
        except json.JSONDecodeError as error:
            print(f"{label}: invalid JSON ({error})", file=sys.stderr)
            return 1
        worst = 0
        for json_path, item_text in iter_json_target_strings(parsed):
            item_status, messages = check_text(
                item_text,
                language,
                f"{label} [{json_path}]",
                register=register,
                strict_register=strict_register,
                strict_orthography=strict_orthography,
            )
            for msg in messages:
                print(msg)
            worst = max(worst, item_status)
        return worst

    status, messages = check_text(
        text,
        language,
        label,
        register=register,
        strict_register=strict_register,
        strict_orthography=strict_orthography,
    )
    for msg in messages:
        print(msg)
    return status


def _configure_utf8_stdio() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Flag missing diacritics, script/punctuation defects, register slips, "
            "and non-NFC text in UTF-8 prose or JSON i18n catalogs."
        )
    )
    parser.add_argument("files", nargs="+", type=Path, help="Files to inspect (use '-' for stdin)")
    parser.add_argument(
        "--language",
        "--lang",
        dest="language",
        default="auto",
        help=(
            "target language or BCP 47 tag; unsupported languages still receive "
            "Unicode checks and exit successfully when clean; default: auto"
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="parse input as JSON i18n catalog (also auto-enabled for .json files)",
    )
    parser.add_argument(
        "--register",
        default=None,
        help="optional politeness/register profile (advisory by default; e.g. de-du, de-sie, fr-vous, ja-keigo, ja-edo, ko-formal)",
    )
    parser.add_argument(
        "--strict-register",
        action="store_true",
        help="treat --register findings as blocking (exit code 1) instead of advisory",
    )
    parser.add_argument(
        "--strict-orthography",
        action="store_true",
        help="treat advisory punctuation signals (Spanish ¿¡, Japanese ASCII punctuation) as blocking (exit code 1)",
    )
    args = parser.parse_args()

    return max(
        check_file(
            path,
            args.language,
            json_mode=args.json,
            register=args.register,
            strict_register=args.strict_register,
            strict_orthography=args.strict_orthography,
        )
        for path in args.files
    )


if __name__ == "__main__":
    raise SystemExit(main())
