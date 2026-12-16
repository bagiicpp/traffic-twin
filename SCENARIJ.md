# Scenarij predstavitve

[TrafficTwin · lokalna predstavitev](site/index.html) · 18 diapozitivov · približno 8–10 minut s premori in animacijami · največ 15 minut skupaj z vprašanji

- Besedilo v *(poševnem tisku)* je navodilo, ne za branje.
- **|** pomeni kratek premor. Vdihni, poglej publiko.
- Ne učita se na pamet vsake besede. Zapomnita si prvi in zadnji stavek vsakega diapozitiva.

---

## 1 · Zakaj stojimo na rdeči, ko nihče ne pelje?

**[BLAGOJA]**
*(Počakaj, da je v prostoru tišina.)*

Ura je enajst zvečer. Stojite na rdeči. Levo nikogar. Desno nikogar. **|** In vseeno čakate.

Kdo od vas je to že doživel? *(Dvigni roko, počakaj.)*

**[PETAR]**
Kaj pa, če bi semafor vedel, koliko vozil bo pripeljalo v naslednjih 15 minutah? Bi zaradi tega čakali manj?

## 2 · Kako delujejo križišča zdaj?

**[PETAR]**
*(Pusti, da se avto ustavi. Dve sekundi tišine.)*

Poglejte ta avto. Prečna cesta je prazna, voznik pa vseeno čaka. Semafor s fiksnim načrtom bo preklopil šele, ko bo na vrsti ta smer.

Druga možnost je, da se semafor odzove, ko detektor zazna vozilo. Ali bi se lahko na prihod vozil pripravili še prej?

## 3 · Kaj če bi semafor vedel vnaprej?

**[BLAGOJA]**
Zdaj poglejte isto križišče. **|** Predstavljajte si, da semafor pričakuje več prometa iz te smeri in pravočasno prilagodi zeleno luč.

*(Počakaj, da avto zapelje skozi zeleno.)*

V tej ponazoritvi avto prevozi križišče brez ustavljanja. V raziskavi smo napovedovali število vozil v posameznem časovnem obdobju. Kako dobro to deluje, smo preverili s podatki.

## 4 · Od meritev do odločitve

**[PETAR]**
Najprej smo zbrali meritve prometa. Z modelom HistGradientBoosting smo napovedali promet za 15 in 30 minut vnaprej. Nato smo statistično preverili tri hipoteze. Na koncu smo v simulatorju SUMO preizkusili tri načine krmiljenja semaforjev in jih z metodo MAUT primerjali po več kriterijih.

## 5 · Leto prometa v enem mestu

**[BLAGOJA]**
Kje smo dobili podatke? *(Pusti zemljevid, naj potuje. Govori počasi.)*

Začnemo v Evropi. **|** Švica. **|** In mesto Luzern.

*(Ko se prikažejo pike.)*

V zbirki UTD19 imamo za Luzern 158 detektorjev. Rdeče pike označujejo 79 detektorjev, ki so izpolnili naš pogoj zanesljivosti. Sive smo izločili. Meritve so bile na voljo vsake tri minute skozi leto 2015. Zadnjih 55 dni smo prihranili za preizkus modela.

## 6 · RV1 – Ali naš model napove promet natančneje od obeh primerjalnih metod?

**[PETAR]**
Ali naš model napove promet bolje od dveh preprostih metod? Prva ponovi zadnjo meritev, druga uporabi zgodovinsko povprečje. Pri obeh časovnih razmikih smo primerjali povprečno absolutno napako oziroma MAE. Ta nam pove, za koliko se napoved v povprečju razlikuje od meritve, ne glede na smer napake.

## 7 · Preverjanje prve hipoteze

**[BLAGOJA]**
Po ničelni hipotezi model v vsaj eni primerjavi ne zmanjša napake. Po alternativni jo zmanjša v vseh štirih.

*(Pokaži stolpce.)* Za vsak časovni razmik smo imeli 20.000 testnih primerov. V primerjavi z zadnjo meritvijo je napaka manjša za 26 do 28 odstotkov, v primerjavi z zgodovinskim povprečjem pa za 12 do 13 odstotkov. Vse štiri razlike so statistično značilne, zato ničelno hipotezo zavrnemo.

## 8 · RV2 – Ali je ob vikendih manj prometa kot ob delavnikih?

**[PETAR]**
Pričakujemo, da je ob vikendih povprečni dnevni prometni tok manjši. Primerjali smo 249 delavnikov in 99 dni ob koncu tedna. Praznike smo izločili.

## 9 · Preverjanje druge hipoteze

**[PETAR]**
Po ničelni hipotezi je ob vikendih prometa enako ali več, po alternativni pa manj.

*(Pokaži jutranjo konico.)* Ob vikendih te konice skoraj ni. Ponoči je sicer več prometa, čez ves dan pa ga je v povprečju za 15,2 odstotka manj. Ničelno hipotezo zavrnemo.

## 10 · RV3 – Ali vremenski podatki izboljšajo obe napovedi prometa?

**[PETAR]**
Pričakovali smo, da bodo temperatura, padavine, vlaga in veter izboljšali obe napovedi. Zato smo isti model preizkusili z vremenskimi podatki in brez njih. Uporabili smo vremenske meritve z dvournim zamikom.

## 11 · Preverjanje tretje hipoteze

**[PETAR]**
Alternativna hipoteza zahteva izboljšanje pri obeh napovedih. Po ničelni hipotezi pri vsaj eni od njiju ni izboljšanja.

Pri 15 minutah se napaka zmanjša za 0,13 odstotka. Ta učinek je statistično značilen, a zelo majhen. *(Pokaži spodnji interval.)* Pri 30 minutah interval zajame nič, zato skupne ničelne hipoteze ne zavrnemo.

## 12 · Odgovori na raziskovalna vprašanja

**[BLAGOJA]**
*(Sledi vrsticam v tabeli.)* Kako smo pri treh vprašanjih prišli do sedmih primerjav? Pri prvem smo dve metodi primerjali z našim modelom za dva časovna razmika. To so štiri primerjave. Dodamo še eno za vikende in dve za vreme. S Holmovo korekcijo smo pri vseh sedmih skupaj omejili tveganje za vsaj eno napačno zavrnitev ničelne hipoteze na pet odstotkov. Pri prvih dveh vprašanjih smo ničelno hipotezo zavrnili, pri tretjem pa je nismo.

## 13 · En dan, ki ga model ni videl

**[BLAGOJA]**
Poglejmo 15-minutno napoved za en detektor v petek, 20. novembra. Tega dne model med učenjem ni videl.

*(Pokaži na jutranjo konico.)*

Siva črta prikazuje meritve. Oranžna ponovi zadnjo meritev in zato za konico zaostaja. Modra je naša napoved. Model pozna uro in dan v tednu, zato porast ujame prej. Ta dan je bila napaka za 41 odstotkov manjša kot pri oranžni črti. To je primer enega dneva, prvo hipotezo pa smo preverili na vseh 55 testnih dneh.

## 14 · Ali se zato čaka manj?

**[PETAR]**
Ali se boljša napoved pozna tudi voznikom? V simulatorju SUMO smo merili povprečno čakanje na vozilo. Vsak poskus smo ponovili petkrat. Stolpec kaže srednjo od petih vrednosti, črtica pa razpon od najmanjše do največje.

Na križiščih FD104 in FD106 so simulirane kamere v primerjavi s fiksnim načrtom skrajšale čakanje za 12 do 20 odstotkov.

Kaj pridobimo, če kameram dodamo napoved? **|** Zelo malo. Model vsakih 15 minut prilagodi najdaljše dovoljeno trajanje zelene luči. Kamere jo pogosto končajo že prej, zato sprememba te meje redko vpliva na čakanje.

## 15 · Tri križišča, trije načini, hkrati

**[BLAGOJA]**
*(Počakaj nekaj sekund, da se začne samodejno predvajanje posnetka simulacije.)*

Isto križišče, isti promet, trije semaforji. Levo fiksni plan, v sredini kamere, desno kamere z našim modelom. Rdeči avti stojijo, zeleni vozijo.

*(Pokaži povprečno čakanje nad prikazi.)* Primerjajte sredino in desno stran. Če je čakanje skoraj enako, kako izberemo med njima? Kaj pa, če se rezultati med ponovitvami razlikujejo ali del detektorjev odpove?

## 16 · MAUT · Kako iz štirih meritev dobimo eno oceno?

**[BLAGOJA]**
*(Prvih osem sekund se drevo izriše samo. Sledi štirim meritvam, dvema vejama in končni oceni.)*

Z metodo MAUT smo čakanje, stabilnost in delovanje ob okvarah združili v eno oceno. Poglejmo, kako.

*(Pokaži štiri meritve.)* To so rezultati kamer z modelom na križišču FD106 za 17. december. Brez okvar je bila mediana petih povprečnih časov čakanja 28,7 sekunde. Razlika med najdaljšim in najkrajšim povprečjem je bila 1,4 sekunde. Manjši razpon pomeni bolj ponovljiv rezultat. Ko je odpovedalo 20 odstotkov detektorjev, je čakanje znašalo 32,8 sekunde, pri 40 odstotkih pa 33,5 sekunde.

Kako te številke primerjamo? Vsako pretvorimo v koristnost med nič in ena. Višja ocena je boljša. Pri nič sekundah je koristnost ena. Nato enakomerno pada do nič pri 60 sekundah čakanja oziroma 10 sekundah razpona. Tako za 28,7 sekunde čakanja dobimo približno 0,52.

*(Pokaži obe veji.)* Delovanju brez okvar smo namenili 70 odstotkov skupne teže. Znotraj te veje gre 80 odstotkov čakanju in 20 odstotkov razponu. Preostalih 30 odstotkov skupne teže smo enakomerno razdelili med obe stopnji okvar. Ko utežene koristnosti seštejemo, dobimo za ta dan oceno **0,5468**. Zdaj pa poglejmo, kako se obnesejo vsi trije načini.

## 17 · MAUT · Kaj se spremeni, če razpon izpustimo?

**[PETAR]**
*(Od 0 do 9 sekund. Začni takoj ob prehodu. Prikaz se spreminja sam.)*

V povprečju devetih scenarijev vodijo kamere z modelom. Prednost jim daje manjši razpon med ponovitvami.

*(Od 9. do 13. sekunde. Pokaži spreminjanje uteži.)*

Kaj se zgodi, če razpon izpustimo?

*(Ko se vrstni red ustali, pokaži prvi dve mesti.)*

Zdaj so prve kamere brez modela z oceno **0,4972**, tik za njimi pa kamere z modelom z **0,4959**. Kaj smo spremenili? V veji brez okvar smo vso težo prenesli na čakanje. Obe stopnji okvar še vedno štejeta enako kot prej.

Vsako od treh križišč smo preizkusili v treh različnih dneh. Vseh devet scenarijev šteje enako. Brez okvar je čakanje pri obeh načinih skoraj enako. Pri 40 odstotkih okvar pa so vozila s kamerami brez modela čakala manj. Ko razpon izpustimo, ta razlika odloči. Tako smo preverili, kako občutljiva je izbira na naše prioritete.

## 18 · Kaj vemo in česa še ne

**[PETAR]**
Promet smo napovedali natančneje od obeh primerjalnih metod. Ob vikendih je jutranja konica precej manj izrazita. Vreme z dvournim zamikom je k natančnosti prispevalo zelo malo.

**[BLAGOJA]**
Pri začetnih utežeh MAUT imajo zaradi bolj ponovljivih rezultatov rahlo prednost kamere z modelom. Če nas zanima samo čakanje, imajo rahlo prednost kamere brez modela. **|** In kaj to pomeni za voznika z začetka? Promet znamo napovedati, naslednji izziv pa je, kako napoved uporabiti, da bo voznik res čakal manj.

**[OBA]**
Hvala. Vprašanja?

---

## Možna vprašanja

**Zakaj ste uporabili MAUT?** · [BLAGOJA]
Pri podobnem čakanju nas je zanimalo še, kako ponovljivi so rezultati in kaj se zgodi ob okvarah. MAUT nam omogoča, da pokažemo, koliko vsak kriterij prispeva k izbiri.

**Kako ste izbrali uteži in meje?** · [BLAGOJA]
Uteži izražajo našo presojo. Največjo težo smo dali čakanju pri normalnem delovanju, ker nas je najprej zanimalo, koliko časa izgubi voznik. Meji 60 in 10 sekund sta izbrani referenčni vrednosti. Pri teh mejah in nad njima je koristnost nič. Na 17. diapozitivu preverimo vpliv spremembe uteži.

**Kako bi oceno izračunali ročno?** · [BLAGOJA]
Za čakanje izračunamo 1 − 28,7 / 60 ≈ 0,522, za razpon pa 1 − 1,4 / 10 = 0,86. Skupni uteži sta 0,70 × 0,80 = 0,56 in 0,70 × 0,20 = 0,14. Vsaka stopnja okvar ima utež 0,15. Z nezaokroženimi koristnostmi dobimo

0,56 × (1 − 28,7 / 60) + 0,14 × (1 − 1,4 / 10) + 0,15 × (1 − 32,8 / 60) + 0,15 × (1 − 33,5 / 60) ≈ **0,5468**.

**Zakaj je na prvem prikazu 0,5468, na naslednjem pa 0,5467?** · [PETAR]
Prva ocena velja za eno križišče in en dan. Druga je povprečje ocen vseh devetih scenarijev pri začetnih utežeh. Takrat imajo kamere brez modela 0,5393, fiksni načrt pa 0,5026. Ocene so na lestvici od nič do ena in ne povedo, koliko odstotkov čakanja smo prihranili.

**Ali je model zagotovo boljši?** · [PETAR]
Razlika v ocenah je majhna in vrstni red se ob spremembi uteži obrne. MAUT razvrsti možnosti glede na izbrane prioritete. Iz te razvrstitve ne moremo sklepati o statistični značilnosti razlik.

**Zakaj niste uporabili vseh 158 senzorjev?** · [BLAGOJA]
Preostali so imeli preveč manjkajočih ali napačnih meritev. Obdržali smo tiste z vsaj 175 zanesljivimi dnevi v učnem obdobju.

**Zakaj napoved ne skrajša čakanja?** · [PETAR]
V naši simulaciji model spreminja samo najdaljši zeleni čas. Kamere pa zeleno pogosto končajo prej, zato ta meja redko odloča.

**Kaj pa, če bi bila napoved popolna?** · [PETAR]
Tudi to smo preizkusili. Rezultat je bil skoraj enak. Ovira torej ni natančnost napovedi, ampak način, kako jo semafor uporabi.

**Kateri model ste uporabili?** · [BLAGOJA]
HistGradientBoosting. To je veliko majhnih odločitvenih dreves, pri katerih vsako popravlja napake prejšnjih.

**Ali bi to delovalo v Mariboru?** · [PETAR]
Postopek bi bil enak, model pa bi morali naučiti na mariborskih podatkih. Tega še nismo preizkusili.

**Koliko je simulacija podobna resničnosti?** · [BLAGOJA]
Ceste in količina prometa temeljijo na pravih podatkih. Zavijanja in semaforske plane smo ocenili, ker niso javno dostopni.
