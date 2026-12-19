# La chaîne WhatsApp : création et messages prêts

Meta ne permet pas de créer une chaîne depuis l'API. Ça se fait en 30 secondes dans l'application WhatsApp, sur ton téléphone. Les textes ci-dessous sont à copier-coller.

---

## 1. Créer la chaîne

1. Ouvre WhatsApp → onglet **Actus** (en bas, l'icône cercle).
2. Appuie sur **+** → **Nouvelle chaîne**.
3. Colle le **nom** et la **description** ci-dessous.
4. Appuie sur **Créer**.
5. Dans la chaîne : **⋯** → **Partager** → **Copier le lien**.
6. Envoie-moi ce lien : je le mets dans le bot (`CHANNEL_URL`).

### Nom de la chaîne (choisis un)

```
Telechaje Videyo
```
ou
```
Video Downloader
```

### Description de la chaîne

```
Videyo TikTok san logo, videyo Facebook, Instagram ak X.
Yon sèl kote pou tout mizajou bot la.
```

Version française, si tu préfères :

```
Vidéos TikTok sans logo, vidéos Facebook, Instagram et X.
Toutes les nouvelles du bot, au même endroit.
```

---

## 2. Les 3 premiers posts (à épingler)

### Post 1 — Bienvenue

```
👋 Byenveni sou kanal la.

Isit la w ap jwenn :
✅ videyo TikTok san logo
✅ videyo Facebook, Instagram ak X
🔧 mizajou ak antretyen bot la

Pou telechaje : voye yon lyen bay bot la an prive.
```

### Post 2 — Kijan pou itilize

```
📌 KIJAN POU ITILIZE BOT LA

1️⃣ Kopye lyen yon videyo
2️⃣ Kole l nan diskisyon bot la
3️⃣ Videyo a rive nan kèk segonn

✅ TikTok san logo
✅ Facebook, Instagram Reels, X (Twitter)
❌ Videyo prive oswa « sansib »
```

### Post 3 — Règ

```
📏 RÈG

• 1 lyen = 1 videyo
• Pa fè spam : 20 demand pa èdtan
• Videyo prive oswa sansib pa ka telechaje
• Bot la gratis
```

---

## 3. Posts d'entretien

### Remise à zéro du quota (le 1er du mois)

```
✅ NOU REPATI

Kota mwa a remèt a zewo.
Bot la aktif ankò, ou mèt voye lyen w yo. 🎬
```

### Quota épuisé (quand le bot ne répond plus)

```
🌙 KOTA ATEN

1 000 mesaj gratis mwa a fini.
Bot la rekòmanse premye jou mwa k ap vini an.

Mèsi pou pasyans ou 🙏
```

### Maintenance

```
🔧 ANTRE TÈN

Bot la nan antretyen pou kèk minit.
M ap di w isit la lè l tounen anliy.
```

---

## Quand poster quoi

| Moment | Post |
|---|---|
| Le 1er du mois | Remise à zéro |
| Quand le bot se tait | Quota épuisé |
| Avant une mise à jour | Maintenance |
| Nouvel abonné | Posts 1 et 2 (épinglés) |

Rappel : poster dans la chaîne **ne consomme aucun** des 1 000 messages du bot.

---

## Où mettre le lien de la chaîne

1. Dans la **description du profil** du bot (gratuit).
2. Dans la variable `CHANNEL_URL` sur Render : le lien s'ajoute alors automatiquement à la réponse `menu`.
