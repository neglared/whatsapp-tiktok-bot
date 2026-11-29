# Démarrage — les 3 dernières étapes

Tout le reste est déjà fait. Il ne reste que ce que toi seul peux faire.

---

## 1. Ajouter le numéro 50955056448 (15 min)

1. Ouvre **developers.facebook.com** → ton application → **WhatsApp** → **Configuration de l'API**
2. Clique **Ajouter un numéro de téléphone**
3. Renseigne le nom affiché (ex. « TikTok Saver ») et le numéro **+509 5505 6448**
4. Choisis **SMS** → saisis le code reçu
5. Copie le nouvel **ID du numéro de téléphone** (15 chiffres)

⚠️ Si Meta demande une carte bancaire : **passe l'étape**. Les 1 000 premiers messages du mois sont livrés sans moyen de paiement.

---

## 2. Mettre à jour Render (2 min)

Render → ton service → **Environment** :

| Variable | Valeur |
|---|---|
| `PHONE_NUMBER_ID` | le nouvel ID copié à l'étape 1 |
| `ACCESS_TOKEN` | ton jeton permanent (déjà dans `.env`) |
| `DAILY_LIMIT` | `0` |
| `MONTHLY_LIMIT` | `1000` |

Puis **Save** → Render redéploie tout seul.

Vérifie ensuite : `https://whatsapp-tiktok-bot.onrender.com/health` doit afficher
`ok | illimité aujourd'hui, 0/1000 ce mois-ci`.

---

## 3. Tester (5 min)

1. Envoie un lien TikTok depuis **ton** WhatsApp au 50955056448
2. La vidéo doit arriver en quelques secondes
3. Teste un lien invalide : le bot doit répondre par un message clair
4. Teste 21 fois d'affilée : l'anti-spam doit te calmer

---

## Ensuite

- Crée la chaîne WhatsApp avec **ton numéro personnel** (pas le 50955056448)
- Copie les messages de `ANNONCES.md`
- Mets le lien de la chaîne dans `CHANNEL_URL` (Render → Environment) et dans la description du profil du bot

---

## Rappel des limites réelles

| Élément | Valeur |
|---|---|
| Limite par personne | **aucune** |
| Plafond global | **1 000 messages/mois** (Meta) |
| Coût | **0 $** |
| Au-delà de 1 000 | bloqué jusqu'au 1er du mois |
| Anti-spam | 20 demandes/heure par personne |
