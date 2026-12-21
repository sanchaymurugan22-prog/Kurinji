"""Animals of the Nilgiris: what Kurinji knows about each one.

Used to check the place and time, to hide rare animals, and as notes for the chat.
Status: LC least concern, NT near threatened, VU vulnerable, EN endangered (IUCN Red List).
Active: day, night, or any.
"""
import re

# name | scientific name | kind | active | status | Tamil | Hindi | note
TABLE = """
Asian elephant|Elephas maximus|mammal|any|EN|ஆசிய யானை|एशियाई हाथी|The largest land animal of Asia. Females and calves live in herds led by an older female. They need water every day and use old paths called corridors.
Gaur|Bos gaurus|mammal|any|VU|காட்டெருமை|गौर|The largest wild cattle in the world. Dark body with white legs. Eats grass at forest edges, often early and late in the day.
Leopard|Panthera pardus|mammal|any|VU|சிறுத்தை|तेंदुआ|Spotted big cat that lives alone and climbs well. Mostly active at night near people.
Tiger|Panthera tigris|mammal|any|EN|புலி|बाघ|Striped big cat that lives alone. The Mudumalai, Bandipur, Nagarahole and Wayanad forests together hold one of the largest tiger populations.
Spotted deer|Axis axis|mammal|day|LC|புள்ளிமான்|चीतल|Reddish deer with white spots, also called chital. Lives in herds in open forest. Its sharp alarm call warns of tigers and leopards.
Sambar|Rusa unicolor|mammal|any|VU|கடமான்|सांभर|Large brown deer, active mostly from evening to morning. Its loud honk is an alarm call.
Barking deer|Muntiacus muntjak|mammal|any|LC|கேளையாடு|काकड़|Small deer with a call like a dog's bark. Usually alone.
Indian chevrotain|Moschiola indica|mammal|night|LC|சருகுமான்|पिसूरी|Tiny spotted animal, also called mouse deer. Shy and active at night.
Four-horned antelope|Tetracerus quadricornis|mammal|day|VU|நாற்கொம்பு மான்|चौसिंगा|Small antelope of dry forest. Males can have four horns.
Blackbuck|Antilope cervicapra|mammal|day|LC|புல்வாய்|काला हिरण|Antelope of open dry land, found in the Moyar valley.
Nilgiri tahr|Nilgiritragus hylocrius|mammal|day|EN|வரையாடு|नीलगिरि तहर|Mountain goat found only in the Western Ghats. The state animal of Tamil Nadu. Lives on high grassland and cliffs, as in Mukurthi.
Lion-tailed macaque|Macaca silenus|mammal|day|EN|சிங்கவால் குரங்கு|सिंहपुच्छ मकाक|Black monkey with a pale mane, found only in the Western Ghats rainforest. Lives in trees and eats fruit.
Bonnet macaque|Macaca radiata|mammal|day|VU|நாட்டுக் குரங்கு|बोनट बंदर|Common brown monkey of south India, often seen near roads and villages.
Nilgiri langur|Semnopithecus johnii|mammal|day|VU|நீலகிரி மந்தி|नीलगिरि लंगूर|Black leaf-eating monkey with a brown head, found only in the Western Ghats. Its deep hoots are heard in shola forest.
Tufted gray langur|Semnopithecus priam|mammal|day|NT|சாம்பல் மந்தி|धूसर लंगूर|Grey leaf-eating monkey with a black face, common in dry forest.
Dhole|Cuon alpinus|mammal|day|EN|செந்நாய்|सोनकुत्ता|Red wild dog that hunts in packs and talks with whistles.
Sloth bear|Melursus ursinus|mammal|night|VU|தேன் கரடி|भालू|Shaggy black bear that eats termites, ants, honey and fruit. Can be dangerous when surprised.
Striped hyena|Hyaena hyaena|mammal|night|NT|கழுதைப்புலி|लकड़बग्घा|Eats dead animals. Lives in the dry lower country.
Golden jackal|Canis aureus|mammal|any|LC|நரி|सियार|Howls at dusk and dawn.
Jungle cat|Felis chaus|mammal|any|LC|காட்டுப்பூனை|जंगली बिल्ली|Plain brown wild cat of grassland and forest edge.
Leopard cat|Prionailurus bengalensis|mammal|night|LC|சிறுத்தைப் பூனை|तेंदुआ बिल्ली|Small spotted wild cat, the size of a house cat.
Wild boar|Sus scrofa|mammal|any|LC|காட்டுப்பன்றி|जंगली सूअर|Digs the ground for roots. Often enters farms at night.
Indian crested porcupine|Hystrix indica|mammal|night|LC|முள்ளம்பன்றி|साही|Large rodent with long quills.
Indian hare|Lepus nigricollis|mammal|night|LC|காட்டு முயல்|जंगली खरगोश|Grey-brown hare with a dark patch on its neck.
Indian giant squirrel|Ratufa indica|mammal|day|LC|மலை அணில்|शेकरू|Large red and black squirrel of the tree tops. Gives a loud rattling call.
Small Indian civet|Viverricula indica|mammal|night|LC|புனுகுப்பூனை|छोटा कस्तूरी बिलाव|Spotted, long-bodied animal that stays on the ground.
Common palm civet|Paradoxurus hermaphroditus|mammal|night|LC|மரநாய்|ताड़ बिलाव|Climbs trees at night and eats fruit.
Nilgiri marten|Martes gwatkinsii|mammal|day|VU|நீலகிரி மார்ட்டன்|नीलगिरि मार्टन|Rare dark animal with a yellow throat, found only in the Western Ghats.
Stripe-necked mongoose|Urva vitticolla|mammal|day|LC|பட்டைக்கழுத்துக் கீரி|धारीदार गर्दन नेवला|Large reddish mongoose with a black line on its neck.
Indian pangolin|Manis crassicaudata|mammal|night|EN|எறும்புத்தின்னி|पैंगोलिन|Covered in scales. Eats ants and termites. Often caught by poachers.
Domestic cattle|Bos taurus|farm|any||மாடு|गाय|Farm animal.
Domestic dog|Canis familiaris|farm|any||நாய்|कुत्ता|Can chase wildlife and carry diseases into the forest.
Domestic cat|Felis catus|farm|any||பூனை|बिल्ली|House animal.
Domestic goat|Capra hircus|farm|any||ஆடு|बकरी|Farm animal.
Domestic horse|Equus caballus|farm|any||குதிரை|घोड़ा|Farm animal, common around Ooty.
Domestic chicken|Gallus gallus|farm|day||கோழி|मुर्गी|Farm bird.
Malabar whistling thrush|Myophonus horsfieldii|bird|day|LC|சீழ்க்கைப் பூங்குருவி|मालाबार कस्तूरा|Dark blue bird of forest streams. Its whistle sounds like a person whistling a tune, often before sunrise.
Grey junglefowl|Gallus sonneratii|bird|day|LC|காட்டுக்கோழி|जंगली मुर्गा|Wild relative of the farm chicken. Its broken crow is heard at dawn.
Indian peafowl|Pavo cristatus|bird|day|LC|மயில்|मोर|National bird of India. Loud wailing calls.
Asian koel|Eudynamys scolopaceus|bird|day|LC|குயில்|कोयल|Cuckoo that calls a rising ko-el. Lays its eggs in crows' nests.
Red-whiskered bulbul|Pycnonotus jocosus|bird|day|LC|செம்மீசைச் சின்னான்|सिपाही बुलबुल|Cheerful bird with a black crest and red cheek patch, common in gardens and tea estates.
Nilgiri laughingthrush|Montecincla cachinnans|bird|day|EN|நீலகிரி சிரிப்பான்|नीलगिरि लाफिंगथ्रश|Found only in the Nilgiri hills, in shola forest. Its call sounds like laughing.
Nilgiri sholakili|Sholicola major|bird|day|EN|நீலகிரி சோலைக்கிளி|नीलगिरि शोलाकिली|Small blue bird found only in high shola forest of the Nilgiris and nearby hills.
Nilgiri pipit|Anthus nilghiriensis|bird|day|VU|நீலகிரி நெட்டைக்காலி|नीलगिरि पिपिट|Small streaked bird of high grassland in the Western Ghats.
Nilgiri wood pigeon|Columba elphinstonii|bird|day|VU|நீலகிரி காட்டுப்புறா|नीलगिरि कबूतर|Large forest pigeon with a deep owl-like call.
Black-and-orange flycatcher|Ficedula nigrorufa|bird|day|LC|கருப்பு ஆரஞ்சு ஈப்பிடிப்பான்|काला-नारंगी फ्लाईकैचर|Small bright bird of the shola undergrowth, found only in the southern Western Ghats.
Malabar grey hornbill|Ocyceros griseus|bird|day|VU|மலபார் சாம்பல் இருவாச்சி|मालाबार धूसर धनेश|Its loud call sounds like a person laughing.
Crested serpent eagle|Spilornis cheela|bird|day|LC|கொண்டைப் பாம்புக் கழுகு|चोटीदार साँप चील|Circles over forest with a clear whistled call. Eats snakes.
Brown boobook|Ninox scutulata|bird|night|LC|வேட்டை ஆந்தை|भूरा उल्लू|Owl with a soft double hoot, oo-uk, repeated at night.
Indian scops owl|Otus bakkamoena|bird|night|LC|சிறு ஆந்தை|भारतीय स्कॉप्स उल्लू|Small owl with ear tufts and a soft single what call.
Spotted owlet|Athene brama|bird|night|LC|புள்ளி ஆந்தை|चित्तीदार उल्लू|Small owl of open land that calls with loud screeches and chuckles.
"""
KEYS = ("name", "sci", "kind", "active", "status", "ta", "hi", "note")
ANIMALS = [dict(zip(KEYS, line.split("|"))) for line in TABLE.strip().splitlines()]
BY_NAME = {a["name"].lower(): a for a in ANIMALS}
BY_SCI = {a["sci"].lower(): a for a in ANIMALS}
# Older or other names the models may use for the same animal
# Wild mammals of south India that have no note above. A photo model often mixes them up with animals from other countries.
ALSO_HERE = {"urva smithii", "urva edwardsii", "lutra lutra", "aonyx cinereus", "lutrogale perspicillata", "paradoxurus jerdoni", "viverra civettina",
             "petaurista philippensis", "petinomys fuscocapillus", "funambulus palmarum", "funambulus tristriatus", "funambulus sublineatus", "prionailurus rubiginosus",
             "prionailurus viverrinus", "canis lupus", "vulpes bengalensis", "boselaphus tragocamelus", "gazella bennettii", "mellivora capensis", "pteropus medius",
             "bandicota indica", "suncus murinus", "bubalus bubalis", "homo sapiens"}
# Groups with only one wild member in the Nilgiris. If the model is sure about the group, this must be the animal.
ONLY_ONE = [
    ("Asian elephant", {"elephas", "loxodonta"}), ("Sloth bear", {"melursus", "ursus", "tremarctos", "helarctos"}),
    ("Nilgiri tahr", {"nilgiritragus", "hemitragus", "pseudois", "rupicapra", "naemorhedus", "capricornis", "budorcas", "oreamnos", "ammotragus", "arabitragus"}),
    ("Nilgiri marten", {"martes", "pekania"}), ("Barking deer", {"muntiacus", "elaphodus"}), ("Indian crested porcupine", {"hystrix", "atherurus"}),
    ("Indian pangolin", {"manis", "smutsia", "phataginus"}), ("Striped hyena", {"hyaena", "crocuta", "parahyaena"}), ("Indian peafowl", {"pavo"}),
    ("Indian giant squirrel", {"ratufa"}),
]
WILD_GOATS = {"capra ibex", "capra nubiana", "capra sibirica", "capra falconeri", "capra pyrenaica", "capra walie", "ovis ammon", "ovis gmelini", "ovis canadensis", "ovis dalli", "ovis musimon"}
OTHER = {"semnopithecus dussumieri": "semnopithecus priam", "muntiacus vaginalis": "muntiacus muntjak", "muntiacus malabaricus": "muntiacus muntjak", "trachypithecus johnii": "semnopithecus johnii", "hemitragus hylocrius": "nilgiritragus hylocrius",
         "semnopithecus entellus": "semnopithecus priam", "canis lupus familiaris": "canis familiaris", "bos indicus": "bos taurus",
         "herpestes vitticollis": "urva vitticolla", "trochalopteron cachinnans": "montecincla cachinnans", "garrulax cachinnans": "montecincla cachinnans",
         "myiomela major": "sholicola major", "eudynamys scolopacea": "eudynamys scolopaceus", "cervus unicolor": "rusa unicolor"}
WORDS = {a["name"]: [a["ta"], a["hi"]] for a in ANIMALS}
STATUS = {"LC": "least concern", "NT": "near threatened", "VU": "vulnerable", "EN": "endangered"}


def find(text):
    """An animal from its common or scientific name, or None."""
    key = re.sub(r"[_\s]+", " ", text or "").strip().lower()
    return BY_NAME.get(key) or BY_SCI.get(OTHER.get(key, key))


def lives_here(sci):
    """For mammals of south India: True or False."""
    return bool(find(sci)) or sci.lower() in ALSO_HERE


def only_one(sci):
    """The one animal of this group that lives in the Nilgiris, or None."""
    sci = sci.lower()
    if sci in WILD_GOATS:
        return "Nilgiri tahr"
    return next((name for name, group in ONLY_ONE if sci.split()[0] in group), None) if sci else None


def is_rare(text):
    a = find(text)
    return bool(a and a["status"] in ("VU", "EN"))


def notes():
    """One short text per animal, for the chat to read."""
    for a in ANIMALS:
        if a["kind"] == "farm":
            continue
        when = {"day": "Active in the day.", "night": "Active at night."}.get(a["active"], "Active by day and night.")
        yield a["name"], f"{a['name']} ({a['sci']}), Tamil: {a['ta']}, Hindi: {a['hi']}. {a['note']} {when} IUCN status: {STATUS[a['status']]}."
