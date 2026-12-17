// med_ai.js — Medical Formulary & Real-time AI Clinical Recommendation Engine

export const CLINICAL_MEDICATIONS = [
  // Antipyretics / Analgesics / Anti-inflammatory
  { name: "Paracetamol 650mg", defaultSig: "1 tablet thrice daily after food", category: "Antipyretic / Pain", keywords: ["fever", "headache", "body ache", "temperature", "pyrexia", "pain"] },
  { name: "Paracetamol 500mg", defaultSig: "1 tablet thrice daily after food", category: "Antipyretic / Pain", keywords: ["fever", "mild fever", "headache", "pain"] },
  { name: "Dolo 650mg", defaultSig: "1 tablet thrice daily after food for 3-5 days", category: "Antipyretic / Pain", keywords: ["fever", "high fever", "body ache", "headache", "chills"] },
  { name: "Calpol 650mg", defaultSig: "1 tablet twice daily after food", category: "Antipyretic", keywords: ["fever", "headache", "pain"] },
  { name: "Combiflam (Ibuprofen + Paracetamol)", defaultSig: "1 tablet twice daily after food", category: "Analgesic / Anti-inflammatory", keywords: ["severe pain", "headache", "body ache", "joint pain", "toothache"] },
  { name: "Ibuprofen 400mg", defaultSig: "1 tablet twice daily with food", category: "NSAID / Pain", keywords: ["pain", "inflammation", "swelling", "joint pain", "arthritis"] },
  { name: "Aceclofenac 100mg + Paracetamol 325mg (Zerodol-P)", defaultSig: "1 tablet twice daily after food", category: "NSAID / Pain", keywords: ["back pain", "neck pain", "body ache", "joint pain", "sprain"] },
  { name: "Aceclofenac 100mg + Serratiopeptidase 15mg (Zerodol-S)", defaultSig: "1 tablet twice daily after food", category: "Anti-inflammatory", keywords: ["swelling", "edema", "injury", "trauma"] },
  { name: "Diclofenac 50mg (Voveran)", defaultSig: "1 tablet twice daily after food", category: "NSAID", keywords: ["acute pain", "renal colic", "arthritis", "sprain"] },
  { name: "Tramadol 50mg", defaultSig: "1 capsule SOS for severe pain", category: "Opioid Analgesic", keywords: ["severe pain", "post-op pain", "trauma pain"] },
  { name: "Meftal-Spas (Mefenamic Acid + Dicyclomine)", defaultSig: "1 tablet SOS after food", category: "Antispasmodic", keywords: ["stomach cramps", "abdominal pain", "period pain", "spasms", "menstrual pain"] },
  { name: "Drotaverine 40mg (Drotin)", defaultSig: "1 tablet twice daily for abdominal pain", category: "Antispasmodic", keywords: ["stomach pain", "abdominal cramps", "colic"] },
  
  // Antibiotics & Antimicrobials
  { name: "Azithromycin 500mg (Azee)", defaultSig: "1 tablet once daily before food for 3-5 days", category: "Antibiotic (Macrolide)", keywords: ["throat infection", "sore throat", "tonsillitis", "cough", "chest infection", "fever"] },
  { name: "Amoxicillin 500mg", defaultSig: "1 capsule thrice daily after food for 5 days", category: "Antibiotic (Penicillin)", keywords: ["bacterial infection", "ear pain", "dental infection", "throat"] },
  { name: "Amoxicillin + Clavulanic Acid 625mg (Augmentin)", defaultSig: "1 tablet twice daily after food for 5-7 days", category: "Antibiotic (Broad Spectrum)", keywords: ["bacterial infection", "sinusitis", "chest infection", "bronchitis", "wound infection", "fever"] },
  { name: "Cefixime 200mg (Taxim-O)", defaultSig: "1 tablet twice daily after food for 5 days", category: "Antibiotic (Cephalosporin)", keywords: ["typhoid", "urinary tract infection", "uti", "respiratory infection", "fever"] },
  { name: "Ciprofloxacin 500mg (Ciplox)", defaultSig: "1 tablet twice daily after food for 5 days", category: "Antibiotic (Fluoroquinolone)", keywords: ["uti", "gastroenteritis", "loose motions", "diarrhea", "wound"] },
  { name: "Levofloxacin 500mg", defaultSig: "1 tablet once daily after food for 5 days", category: "Antibiotic (Fluoroquinolone)", keywords: ["pneumonia", "sinusitis", "uti", "severe cough"] },
  { name: "Doxycycline 100mg", defaultSig: "1 capsule twice daily with water for 7 days", category: "Antibiotic (Tetracycline)", keywords: ["acne", "tick bite", "rickettsia", "skin infection", "bronchitis"] },
  { name: "Metronidazole 400mg (Flagyl)", defaultSig: "1 tablet thrice daily after food for 5 days", category: "Antiprotozoal / Antibacterial", keywords: ["loose motions", "diarrhea", "dysentery", "stomach infection", "dental infection"] },
  { name: "Norfloxacin 400mg + Tinidazole 600mg (Norflox-TZ)", defaultSig: "1 tablet twice daily after food for 3-5 days", category: "Antidiarrheal Antibacterial", keywords: ["loose motions", "watery diarrhea", "stomach infection", "gastroenteritis"] },
  { name: "Nitrofurantoin 100mg", defaultSig: "1 tablet twice daily with food for 7 days", category: "Urinary Antibacterial", keywords: ["burning urination", "uti", "frequent urination", "bladder infection"] },

  // Antihistamines & Allergy & Cough
  { name: "Cetirizine 10mg (Cetzine)", defaultSig: "1 tablet once at bedtime", category: "Antihistamine", keywords: ["cold", "sneezing", "runny nose", "allergy", "itching", "skin rash", "watery eyes"] },
  { name: "Levocetirizine 5mg", defaultSig: "1 tablet once at bedtime", category: "Antihistamine", keywords: ["cold", "allergic rhinitis", "sneezing", "itching", "allergy"] },
  { name: "Montelukast 10mg + Levocetirizine 5mg (Montair-LC)", defaultSig: "1 tablet once at bedtime for 7 days", category: "Antiallergic / Bronchodilator", keywords: ["allergic cough", "wheezing", "asthma", "cold", "chest congestion"] },
  { name: "Fexofenadine 120mg (Allegra)", defaultSig: "1 tablet once daily morning", category: "Non-drowsy Antihistamine", keywords: ["allergy", "urticaria", "hives", "itching", "sneezing"] },
  { name: "Fexofenadine 180mg", defaultSig: "1 tablet once daily for severe allergy", category: "Antihistamine", keywords: ["severe itching", "urticaria", "rash"] },
  { name: "Chlorpheniramine Maleate 4mg", defaultSig: "1 tablet twice daily", category: "Antihistamine", keywords: ["cold", "sneezing", "allergy"] },
  { name: "Cough Syrup Dextromethorphan (Dry Cough)", defaultSig: "10ml thrice daily after food", category: "Antitussive", keywords: ["dry cough", "throat tickle", "irritating cough"] },
  { name: "Cough Syrup Ambroxol + Guaiphenesin (Wet Cough)", defaultSig: "10ml thrice daily after food", category: "Expectorant", keywords: ["wet cough", "phlegm", "mucus", "chest congestion", "productive cough"] },
  { name: "Steam Inhalation with Karvol Plus", defaultSig: "Inhale steam twice daily for 5 minutes", category: "Decongestant", keywords: ["blocked nose", "nasal congestion", "sinus headache", "cold"] },
  { name: "Xylometazoline Nasal Drops 0.1% (Otrivin)", defaultSig: "2 drops in each nostril SOS (max 3 days)", category: "Nasal Decongestant", keywords: ["blocked nose", "nasal blockage", "congestion"] },
  { name: "Salbutamol Inhaler 100mcg (Asthalin)", defaultSig: "2 puffs SOS for breathlessness", category: "Bronchodilator", keywords: ["breathlessness", "asthma", "wheezing", "shortness of breath"] },
  { name: "Budesonide Inhaler 200mcg (Budecort)", defaultSig: "1 puff twice daily with spacer", category: "Inhaled Corticosteroid", keywords: ["asthma", "chronic cough", "copd"] },

  // Gastrointestinal & Antacids
  { name: "Pantoprazole 40mg (Pan 40)", defaultSig: "1 tablet once daily morning empty stomach (30 mins before breakfast)", category: "Proton Pump Inhibitor (PPI)", keywords: ["acidity", "heartburn", "gastric", "stomach pain", "acid reflux", "gerd", "chest burn"] },
  { name: "Pantoprazole 40mg + Domperidone 30mg (Pan-D)", defaultSig: "1 capsule once daily before breakfast", category: "PPI + Antiemetic", keywords: ["acidity", "nausea", "gas", "indigestion", "bloating", "vomiting"] },
  { name: "Omeprazole 20mg (Omez)", defaultSig: "1 capsule once daily morning empty stomach", category: "PPI", keywords: ["acidity", "ulcer", "stomach burn", "gastritis"] },
  { name: "Rabeprazole 20mg + Domperidone (Rablet-D)", defaultSig: "1 capsule once daily before meals", category: "PPI + Prokinetic", keywords: ["acid reflux", "nausea", "indigestion", "gerd"] },
  { name: "Esomeprazole 40mg (Nexpro)", defaultSig: "1 tablet once daily morning empty stomach", category: "PPI", keywords: ["severe acidity", "heartburn", "gerd"] },
  { name: "Antacid Liquid (Digene / Gelusil)", defaultSig: "10ml thrice daily after meals and at bedtime", category: "Antacid", keywords: ["instant acidity", "chest burn", "gas", "stomach burn"] },
  { name: "Ondansetron 4mg (Emeset)", defaultSig: "1 tablet SOS 30 minutes before meals for nausea/vomiting", category: "Antiemetic", keywords: ["vomiting", "nausea", "motion sickness", "retching"] },
  { name: "Domperidone 10mg (Vomistop)", defaultSig: "1 tablet thrice daily 15 minutes before food", category: "Antiemetic / Prokinetic", keywords: ["nausea", "fullness", "bloating", "belching"] },
  { name: "ORS Sachet (Oral Rehydration Salts)", defaultSig: "Dissolve 1 sachet in 1 liter clean drinking water; sip frequently", category: "Electrolyte Replacement", keywords: ["dehydration", "loose motions", "diarrhea", "vomiting", "weakness"] },
  { name: "Racecadotril 100mg", defaultSig: "1 capsule thrice daily for 3 days", category: "Antisecretory Antidiarrheal", keywords: ["loose motions", "acute watery diarrhea"] },
  { name: "Loperamide 2mg", defaultSig: "1 tablet after each loose stool (max 4/day)", category: "Antidiarrheal", keywords: ["traveler diarrhea", "loose stool"] },
  { name: "Lactulose Syrup", defaultSig: "15ml at bedtime with plenty of water", category: "Laxative", keywords: ["constipation", "hard stools", "difficulty passing stool"] },
  { name: "Cremaffin Syrup", defaultSig: "15ml at bedtime", category: "Laxative", keywords: ["constipation", "bowel regulation"] },

  // Cardiovascular & Antihypertensive
  { name: "Telmisartan 40mg (Telma 40)", defaultSig: "1 tablet once daily morning after breakfast", category: "Antihypertensive (ARB)", keywords: ["high blood pressure", "hypertension", "bp high", "raised bp"] },
  { name: "Telmisartan 40mg + Amlodipine 5mg (Telma-AM)", defaultSig: "1 tablet once daily in the morning", category: "Antihypertensive (Combination)", keywords: ["uncontrolled bp", "hypertension", "high blood pressure"] },
  { name: "Amlodipine 5mg (Amlong)", defaultSig: "1 tablet once daily morning", category: "Calcium Channel Blocker", keywords: ["high bp", "hypertension", "elevated bp"] },
  { name: "Atenolol 50mg", defaultSig: "1 tablet once daily morning", category: "Beta Blocker", keywords: ["hypertension", "high pulse", "tachycardia", "palpitations"] },
  { name: "Metoprolol Succinate 25mg", defaultSig: "1 tablet once daily morning", category: "Beta Blocker", keywords: ["angina", "hypertension", "heart rate high", "palpitations"] },
  { name: "Atorvastatin 10mg (Atorva)", defaultSig: "1 tablet once at bedtime", category: "Lipid Lowering / Statin", keywords: ["high cholesterol", "dyslipidemia", "cardiac protection", "lipids"] },
  { name: "Atorvastatin 20mg", defaultSig: "1 tablet once at bedtime", category: "Statin", keywords: ["high cholesterol", "heart risk", "hyperlipidemia"] },
  { name: "Rosuvastatin 10mg (Rosuvas)", defaultSig: "1 tablet once at bedtime", category: "Statin", keywords: ["high cholesterol", "cardiac"] },
  { name: "Aspirin 75mg (Ecosprin 75)", defaultSig: "1 tablet once daily after lunch", category: "Antiplatelet", keywords: ["heart disease", "cad", "stroke prevention", "blood thinner"] },
  { name: "Clopidogrel 75mg (Clopilet)", defaultSig: "1 tablet once daily after food", category: "Antiplatelet", keywords: ["post-stent", "cad", "antiplatelet"] },
  { name: "Sorbitrate 5mg (Isosorbide Dinitrate)", defaultSig: "1 tablet sublingually SOS for acute chest pain", category: "Nitrate / Vasodilator", keywords: ["chest pain", "angina", "ischemic pain"] },

  // Antidiabetic
  { name: "Metformin 500mg (Glycomet 500)", defaultSig: "1 tablet twice daily with meals", category: "Antidiabetic (Biguanide)", keywords: ["diabetes", "high sugar", "type 2 diabetes", "hyperglycemia"] },
  { name: "Metformin 1000mg (Glycomet SR)", defaultSig: "1 tablet once daily with dinner", category: "Antidiabetic", keywords: ["diabetes", "blood sugar", "hyperglycemia"] },
  { name: "Glimepiride 1mg (Amaryl 1)", defaultSig: "1 tablet once daily 15 minutes before breakfast", category: "Sulfonylurea", keywords: ["diabetes", "sugar high", "t2dm"] },
  { name: "Glimepiride 2mg", defaultSig: "1 tablet once daily before breakfast", category: "Sulfonylurea", keywords: ["diabetes", "high fasting sugar"] },
  { name: "Metformin 500mg + Glimepiride 1mg (Glycomet-GP 1)", defaultSig: "1 tablet twice daily with meals", category: "Antidiabetic (Combination)", keywords: ["diabetes", "uncontrolled sugar", "t2dm"] },
  { name: "Vildagliptin 50mg (Galvus)", defaultSig: "1 tablet twice daily before meals", category: "DPP-4 Inhibitor", keywords: ["diabetes", "sugar"] },
  { name: "Dapagliflozin 10mg (Forxiga)", defaultSig: "1 tablet once daily morning", category: "SGLT2 Inhibitor", keywords: ["diabetes", "heart failure", "kidney protection", "blood sugar"] },

  // Vitamins, Minerals & Supplements
  { name: "Vitamin B-Complex + Vitamin C (Becosules)", defaultSig: "1 capsule once daily after lunch for 15 days", category: "Multivitamin", keywords: ["mouth ulcers", "weakness", "fatigue", "tongue soreness", "deficiency"] },
  { name: "Vitamin C 500mg (Limcee / Celin)", defaultSig: "1 chewable tablet once daily after food for 15 days", category: "Vitamin / Immunity", keywords: ["immunity", "cold", "viral infection", "wound healing", "skin"] },
  { name: "Vitamin D3 60,000 IU (Calcirol / D3 Must)", defaultSig: "1 sachet / capsule once weekly with milk for 8 weeks", category: "Bone Health / Vitamin D", keywords: ["body ache", "bone pain", "backache", "fatigue", "vitamin d deficiency"] },
  { name: "Calcium 500mg + Vitamin D3 (Shelcal 500)", defaultSig: "1 tablet once daily after food for 30 days", category: "Mineral Supplement", keywords: ["bone pain", "osteopenia", "calcium deficiency", "joint pain", "weak bones"] },
  { name: "Zincovit Tablet (Multivitamin + Zinc)", defaultSig: "1 tablet once daily after breakfast for 15 days", category: "Multivitamin & Minerals", keywords: ["weakness", "loss of appetite", "post-viral recovery", "fatigue", "immunity"] },
  { name: "Iron + Folic Acid (Orofer-XT)", defaultSig: "1 tablet once daily after food with water (avoid tea/milk)", category: "Hematinic", keywords: ["anemia", "low hemoglobin", "pale", "tiredness", "dizziness", "weakness"] },
  { name: "Neurobion Forte (Vit B1, B6, B12)", defaultSig: "1 tablet once daily after food for 1 month", category: "Neuro-Nutrient", keywords: ["tingling", "numbness in hands/feet", "nerve pain", "diabetic neuropathy", "weakness"] },

  // Topical & External
  { name: "Betadine 10% Ointment (Povidone Iodine)", defaultSig: "Apply thin layer over wound twice daily after cleaning", category: "Topical Antiseptic", keywords: ["wound", "cut", "scrape", "abrasion", "burn"] },
  { name: "Silver Sulfadiazine 1% Cream (Silverex)", defaultSig: "Apply over affected burn area twice daily", category: "Burn Ointment", keywords: ["burn", "scald", "blister"] },
  { name: "Clotrimazole 1% Cream (Candid)", defaultSig: "Apply thinly over affected area twice daily for 2 weeks", category: "Antifungal", keywords: ["fungal infection", "itching", "ringworm", "groin rash", "tinea"] },
  { name: "Mupirocin 2% Ointment (T-Bact)", defaultSig: "Apply to affected skin lesion thrice daily for 5-7 days", category: "Topical Antibiotic", keywords: ["boil", "furuncle", "impetigo", "infected wound", "pus"] },
  { name: "Ciprofloxacin 0.3% Eye/Ear Drops", defaultSig: "2 drops in affected eye/ear thrice daily for 5 days", category: "Ophthalmic/Otic Antibiotic", keywords: ["eye redness", "conjunctivitis", "eye discharge", "ear pain", "ear discharge"] },
  { name: "Carboxymethylcellulose 0.5% Eye Drops (Refresh Tears)", defaultSig: "1-2 drops in both eyes 4 times daily", category: "Lubricant Eye Drops", keywords: ["dry eyes", "burning eyes", "eye strain", "computer screen fatigue"] }
];

// Symptom Patterns to AI Clinical Rules
export const SYMPTOM_RULES = [
  {
    triggers: ["fever", "pyrexia", "temp", "temperature", "chills", "febrile", "body heat"],
    title: "Fever / Pyrexia",
    meds: [
      { name: "Dolo 650mg", sig: "1 tablet thrice daily after food for 3-5 days" },
      { name: "Paracetamol 650mg", sig: "1 tablet thrice daily after food" },
      { name: "Pantoprazole 40mg (Pan 40)", sig: "1 tablet once daily before breakfast" }
    ],
    advice: "Adequate hydration with oral fluids. Cold sponge if temp > 101°F."
  },
  {
    triggers: ["cough", "cold", "throat", "sore throat", "tonsil", "sneezing", "congestion", "phlegm", "runny nose"],
    title: "URTI / Cough & Cold",
    meds: [
      { name: "Azithromycin 500mg (Azee)", sig: "1 tablet once daily before food for 3-5 days" },
      { name: "Cetirizine 10mg (Cetzine)", sig: "1 tablet once at bedtime for 3-5 days" },
      { name: "Montelukast 10mg + Levocetirizine 5mg (Montair-LC)", sig: "1 tablet once at bedtime for 7 days" },
      { name: "Cough Syrup Dextromethorphan (Dry Cough)", sig: "10ml thrice daily after food" }
    ],
    advice: "Warm water gargles thrice daily and steam inhalation recommended."
  },
  {
    triggers: ["headache", "migraine", "head pain", "heaviness in head"],
    title: "Cephalea / Headache",
    meds: [
      { name: "Paracetamol 650mg", sig: "1 tablet SOS after food" },
      { name: "Combiflam (Ibuprofen + Paracetamol)", sig: "1 tablet twice daily after food" }
    ],
    advice: "Adequate rest in a quiet, dark room. Hydrate and check BP."
  },
  {
    triggers: ["acidity", "heartburn", "gastric", "reflux", "gerd", "stomach burn", "chest burn", "gas", "bloating", "indigestion"],
    title: "GERD / Gastritis / Acidity",
    meds: [
      { name: "Pantoprazole 40mg (Pan 40)", sig: "1 tablet once daily morning empty stomach" },
      { name: "Pantoprazole 40mg + Domperidone 30mg (Pan-D)", sig: "1 capsule once daily before breakfast" },
      { name: "Antacid Liquid (Digene / Gelusil)", sig: "10ml thrice daily after meals" }
    ],
    advice: "Take antacid 30 mins before food. Avoid spicy, oily food and caffeine."
  },
  {
    triggers: ["vomit", "vomiting", "nausea", "retching", "feel like vomiting"],
    title: "Nausea & Vomiting",
    meds: [
      { name: "Ondansetron 4mg (Emeset)", sig: "1 tablet SOS 30 mins before meals" },
      { name: "ORS Sachet (Oral Rehydration Salts)", sig: "Dissolve 1 sachet in 1L water, sip frequently" },
      { name: "Pantoprazole 40mg + Domperidone 30mg (Pan-D)", sig: "1 capsule once daily before breakfast" }
    ],
    advice: "Small frequent sips of ORS. Bland diet (congee/toast)."
  },
  {
    triggers: ["loose motion", "diarrhea", "diarrhoea", "watery stool", "motions", "dysentery", "stomach upset"],
    title: "Acute Diarrhea / Gastroenteritis",
    meds: [
      { name: "ORS Sachet (Oral Rehydration Salts)", sig: "Dissolve 1 sachet in 1L water, sip after each stool" },
      { name: "Norfloxacin 400mg + Tinidazole 600mg (Norflox-TZ)", sig: "1 tablet twice daily after food for 3-5 days" },
      { name: "Racecadotril 100mg", sig: "1 capsule thrice daily for 3 days" }
    ],
    advice: "Maintain fluid intake with ORS and coconut water. Avoid dairy products."
  },
  {
    triggers: ["body ache", "body pain", "joint pain", "back pain", "neck pain", "muscle pain", "myalgia", "sprain"],
    title: "Myalgia & Joint Pain",
    meds: [
      { name: "Aceclofenac 100mg + Paracetamol 325mg (Zerodol-P)", sig: "1 tablet twice daily after food" },
      { name: "Pantoprazole 40mg (Pan 40)", sig: "1 tablet once daily before breakfast" },
      { name: "Vitamin D3 60,000 IU (Calcirol / D3 Must)", sig: "1 sachet once weekly with milk for 8 weeks" }
    ],
    advice: "Apply local heat fomentation. Rest affected joints."
  },
  {
    triggers: ["stomach pain", "abdominal pain", "stomach cramp", "colic", "period pain", "cramps"],
    title: "Abdominal Spasms & Pain",
    meds: [
      { name: "Meftal-Spas (Mefenamic Acid + Dicyclomine)", sig: "1 tablet SOS after food" },
      { name: "Drotaverine 40mg (Drotin)", sig: "1 tablet twice daily for abdominal pain" },
      { name: "Pantoprazole 40mg (Pan 40)", sig: "1 tablet once daily before breakfast" }
    ],
    advice: "Warm water pack over abdomen. Seek immediate care if acute rigidity."
  },
  {
    triggers: ["high bp", "blood pressure", "hypertension", "bp high", "raised bp"],
    title: "Hypertension",
    meds: [
      { name: "Telmisartan 40mg (Telma 40)", sig: "1 tablet once daily morning after breakfast" },
      { name: "Amlodipine 5mg (Amlong)", sig: "1 tablet once daily morning" }
    ],
    advice: "Low sodium diet. Monitor BP twice daily and record readings."
  },
  {
    triggers: ["diabetes", "sugar", "high glucose", "t2dm", "fbs", "ppbs"],
    title: "Diabetes Mellitus",
    meds: [
      { name: "Metformin 500mg (Glycomet 500)", sig: "1 tablet twice daily with meals" },
      { name: "Metformin 500mg + Glimepiride 1mg (Glycomet-GP 1)", sig: "1 tablet twice daily with meals" }
    ],
    advice: "Strict diabetic diet. 30 minutes daily brisk walk. Regular sugar tracking."
  },
  {
    triggers: ["allergy", "itching", "rash", "urticaria", "red spots", "hives", "skin allergy"],
    title: "Allergy & Urticaria",
    meds: [
      { name: "Cetirizine 10mg (Cetzine)", sig: "1 tablet once at bedtime" },
      { name: "Fexofenadine 120mg (Allegra)", sig: "1 tablet once daily morning" }
    ],
    advice: "Avoid suspected allergens, spicy foods, and harsh chemical soaps."
  },
  {
    triggers: ["weakness", "tired", "fatigue", "dizzy", "dizziness", "loss of appetite"],
    title: "General Fatigue & Weakness",
    meds: [
      { name: "Zincovit Tablet (Multivitamin + Zinc)", sig: "1 tablet once daily after breakfast for 15 days" },
      { name: "Vitamin B-Complex + Vitamin C (Becosules)", sig: "1 capsule once daily after lunch for 15 days" },
      { name: "ORS Sachet (Oral Rehydration Salts)", sig: "1 sachet in 1L water daily" }
    ],
    advice: "Adequate protein intake and hydration. Sleep 7-8 hours nightly."
  }
];

// Helper to filter medications by query (Google-style autocomplete)
export function searchMedications(query) {
  if (!query || query.trim().length === 0) return [];
  const q = query.trim().toLowerCase();

  const prefixMatches = [];
  const substringMatches = [];

  for (const med of CLINICAL_MEDICATIONS) {
    const medLower = med.name.toLowerCase();
    if (medLower.startsWith(q)) {
      prefixMatches.push(med);
    } else if (medLower.includes(q)) {
      substringMatches.push(med);
    } else if (med.keywords && med.keywords.some(k => k.toLowerCase().startsWith(q) || k.toLowerCase().includes(q))) {
      substringMatches.push(med);
    }
  }

  // Combine and deduplicate
  const combined = [...prefixMatches, ...substringMatches];
  const seen = new Set();
  const results = [];
  for (const m of combined) {
    if (!seen.has(m.name)) {
      seen.add(m.name);
      results.push(m);
    }
  }

  return results.slice(0, 8); // Top 8 suggestions
}

// ============================================================================
// CLINICAL SYMPTOMS KNOWLEDGE BASE & AUTOCOMPLETE SEARCH
// ============================================================================

export const CLINICAL_SYMPTOMS = [
  // General & Constitutional
  { name: "Fever (High Grade / Pyrexia)", category: "General", keywords: ["fever", "temp", "temperature", "pyrexia", "hot", "febrile"] },
  { name: "Fever with Chills & Rigors", category: "General", keywords: ["fever", "chills", "rigor", "shivering", "malaria", "cold"] },
  { name: "Low Grade Fever", category: "General", keywords: ["fever", "mild fever", "evening rise", "warm"] },
  { name: "Generalized Body Ache / Myalgia", category: "General", keywords: ["body ache", "body pain", "myalgia", "muscle ache"] },
  { name: "Severe Fatigue & Weakness", category: "General", keywords: ["weakness", "tired", "fatigue", "exhaustion", "lethargy"] },
  { name: "Loss of Appetite (Anorexia)", category: "General", keywords: ["appetite", "not eating", "food aversion", "anorexia"] },
  { name: "Unexplained Weight Loss", category: "General", keywords: ["weight loss", "thinning", "emaciation"] },
  { name: "Night Sweats", category: "General", keywords: ["sweating", "night sweats", "perspiration"] },
  { name: "Dehydration & Excessive Thirst", category: "General", keywords: ["thirsty", "dry mouth", "dehydration", "dry lips"] },

  // Head, Neck & ENT
  { name: "Headache (Frontal / Throbbing)", category: "ENT & Head", keywords: ["headache", "head pain", "heaviness", "forehead pain"] },
  { name: "Migraine with Aura / Photophobia", category: "ENT & Head", keywords: ["migraine", "one sided headache", "light sensitivity"] },
  { name: "Sore Throat & Pharyngitis", category: "ENT & Head", keywords: ["sore throat", "throat pain", "pharynx", "scratchy throat"] },
  { name: "Difficulty Swallowing (Dysphagia)", category: "ENT & Head", keywords: ["swallowing", "dysphagia", "pain on swallowing", "tonsil"] },
  { name: "Tonsillitis with White Patches", category: "ENT & Head", keywords: ["tonsil", "tonsillitis", "enlarged tonsils"] },
  { name: "Runny Nose & Watery Eyes (Rhinorrhea)", category: "ENT & Head", keywords: ["runny nose", "cold", "rhinorrhea", "nasal discharge", "sneezing"] },
  { name: "Nasal Congestion & Blocked Nose", category: "ENT & Head", keywords: ["blocked nose", "congestion", "stuffy nose", "snuffles"] },
  { name: "Frequent Sneezing & Allergic Rhinitis", category: "ENT & Head", keywords: ["sneezing", "allergy", "morning sneezing"] },
  { name: "Sinus Pressure & Facial Pain", category: "ENT & Head", keywords: ["sinus", "sinusitis", "facial pain", "cheek pain"] },
  { name: "Earache & Throbbing Ear Pain (Otalgia)", category: "ENT & Head", keywords: ["earache", "ear pain", "otalgia"] },
  { name: "Ear Discharge (Otorrhea)", category: "ENT & Head", keywords: ["ear discharge", "pus in ear", "fluid in ear"] },
  { name: "Vertigo, Dizziness & Giddiness", category: "ENT & Head", keywords: ["vertigo", "dizzy", "giddiness", "spinning head"] },
  { name: "Painful Mouth Ulcers (Aphthous)", category: "ENT & Head", keywords: ["mouth ulcer", "canker sore", "tongue ulcer", "blister in mouth"] },
  { name: "Hoarseness of Voice (Laryngitis)", category: "ENT & Head", keywords: ["hoarse voice", "lost voice", "laryngitis", "throat"] },

  // Respiratory
  { name: "Acute Dry Irritating Cough", category: "Respiratory", keywords: ["dry cough", "cough", "throat tickle", "hacking cough"] },
  { name: "Productive Cough with Yellow/Green Phlegm", category: "Respiratory", keywords: ["wet cough", "phlegm", "sputum", "mucus", "productive cough"] },
  { name: "Breathlessness on Exertion (Dyspnea)", category: "Respiratory", keywords: ["breathlessness", "shortness of breath", "dyspnea", "breathing difficulty"] },
  { name: "Wheezing & Asthmatic Tightness", category: "Respiratory", keywords: ["wheezing", "asthma", "whistling sound", "chest congestion"] },
  { name: "Chest Congestion & Heaviness", category: "Respiratory", keywords: ["chest congestion", "phlegm in chest", "heaviness"] },
  { name: "Hemoptysis (Blood in Cough / Sputum)", category: "Respiratory", keywords: ["blood in cough", "hemoptysis", "red sputum"] },

  // Gastrointestinal & Abdominal
  { name: "Acidity, Acid Reflux & GERD", category: "Gastrointestinal", keywords: ["acidity", "acid reflux", "reflux", "gerd", "sour belching"] },
  { name: "Heartburn & Retrosternal Chest Burning", category: "Gastrointestinal", keywords: ["heartburn", "chest burn", "burning sensation"] },
  { name: "Severe Epigastric Abdominal Pain", category: "Gastrointestinal", keywords: ["stomach pain", "epigastric pain", "upper abdominal pain", "gastritis"] },
  { name: "Abdominal Cramps & Spasms (Colic)", category: "Gastrointestinal", keywords: ["stomach cramps", "cramping", "colic", "spasm"] },
  { name: "Nausea & Persistent Vomiting", category: "Gastrointestinal", keywords: ["vomiting", "nausea", "throwing up", "retching"] },
  { name: "Frequent Watery Loose Motions (Diarrhea)", category: "Gastrointestinal", keywords: ["loose motions", "diarrhea", "watery stool", "motions", "upset stomach"] },
  { name: "Dysentery with Stool Mucus & Tenesmus", category: "Gastrointestinal", keywords: ["dysentery", "mucus in stool", "blood in stool", "straining"] },
  { name: "Gas, Severe Bloating & Flatulence", category: "Gastrointestinal", keywords: ["gas", "bloating", "fullness", "indigestion", "belching"] },
  { name: "Dyspepsia & Postprandial Fullness", category: "Gastrointestinal", keywords: ["dyspepsia", "indigestion", "heavy stomach"] },
  { name: "Severe Constipation & Hard Stools", category: "Gastrointestinal", keywords: ["constipation", "hard stool", "difficulty passing stool"] },

  // Cardiovascular
  { name: "Chest Pain / Squeezing Tightness (Angina)", category: "Cardiovascular", keywords: ["chest pain", "angina", "tightness", "cardiac"] },
  { name: "High Blood Pressure (Hypertension)", category: "Cardiovascular", keywords: ["high bp", "hypertension", "elevated bp", "blood pressure"] },
  { name: "Palpitations & Rapid Heartbeat (Tachycardia)", category: "Cardiovascular", keywords: ["palpitations", "racing heart", "tachycardia", "irregular pulse"] },
  { name: "Bilateral Ankle Swelling & Pedal Edema", category: "Cardiovascular", keywords: ["swollen feet", "pedal edema", "ankle swelling", "edema"] },

  // Musculoskeletal & Joint
  { name: "Acute Lower Back Pain (Lumbago)", category: "Musculoskeletal", keywords: ["back pain", "lower back", "lumbago", "sciatica", "lumbar"] },
  { name: "Neck Stiffness & Cervical Pain", category: "Musculoskeletal", keywords: ["neck pain", "stiff neck", "cervical spondylosis"] },
  { name: "Knee Joint Pain & Stiffness", category: "Musculoskeletal", keywords: ["knee pain", "joint pain", "osteoarthritis", "crepitus"] },
  { name: "Multiple Joint Pain & Morning Stiffness", category: "Musculoskeletal", keywords: ["joint pain", "arthritis", "rheumatoid", "morning stiffness"] },
  { name: "Muscle Strain, Sprain & Local Swelling", category: "Musculoskeletal", keywords: ["sprain", "strain", "muscle pain", "swollen joint"] },

  // Urinary & Renal
  { name: "Burning Micturition (Dysuria / UTI)", category: "Urinary", keywords: ["burning urination", "dysuria", "uti", "burning while passing urine"] },
  { name: "Increased Frequency & Urgency of Urination", category: "Urinary", keywords: ["frequent urination", "urgency", "frequent toilet", "polyuria"] },
  { name: "Severe Flank / Renal Angle Pain (Kidney Stone)", category: "Urinary", keywords: ["renal colic", "flank pain", "kidney pain", "stone pain", "ureteric colic"] },
  { name: "Hematuria (Red / Blood-Tinged Urine)", category: "Urinary", keywords: ["blood in urine", "red urine", "hematuria"] },

  // Dermatological & Skin
  { name: "Generalized Skin Itching & Pruritus", category: "Dermatology", keywords: ["itching", "itchy skin", "pruritus", "scratching"] },
  { name: "Allergic Skin Rash & Hives (Urticaria)", category: "Dermatology", keywords: ["rash", "urticaria", "hives", "red spots", "wheals"] },
  { name: "Eczema / Dry Scaly Itchy Patches", category: "Dermatology", keywords: ["eczema", "dermatitis", "dry skin", "scaly skin"] },
  { name: "Painful Skin Boil / Furuncle with Pus", category: "Dermatology", keywords: ["boil", "furuncle", "abscess", "pus", "skin infection"] },
  { name: "Fungal Skin Infection / Ringworm (Tinea)", category: "Dermatology", keywords: ["fungal infection", "ringworm", "tinea", "groin itch"] },
  { name: "Traumatic Wound, Cut or Laceration", category: "Dermatology / Trauma", keywords: ["wound", "cut", "laceration", "injury", "bleeding"] },
  { name: "Superficial Burn & Scald", category: "Dermatology / Trauma", keywords: ["burn", "scald", "blister"] },

  // Endocrine & Metabolic
  { name: "High Blood Sugar & Uncontrolled Diabetes", category: "Endocrine", keywords: ["high sugar", "diabetes", "hyperglycemia", "sugar spikes"] },
  { name: "Excessive Thirst (Polydipsia)", category: "Endocrine", keywords: ["thirst", "polydipsia", "drinking too much water"] },
  { name: "Excessive Urination (Polyuria)", category: "Endocrine", keywords: ["polyuria", "too much urine", "night urination"] },

  // Neurological
  { name: "Tingling, Numbness & Burning in Feet (Neuropathy)", category: "Neurology", keywords: ["numbness", "tingling", "burning feet", "neuropathy", "pins and needles"] },
  { name: "Tremors in Hands", category: "Neurology", keywords: ["tremor", "shaking hands", "shivering"] },
  { name: "Insomnia & Sleep Disturbance", category: "Neurology / Psychiatry", keywords: ["insomnia", "sleeplessness", "poor sleep", "can't sleep"] },
  { name: "Anxiety, Restlessness & Panic", category: "Neurology / Psychiatry", keywords: ["anxiety", "panic", "restlessness", "nervous"] }
];

export function searchSymptoms(query) {
  if (!query || query.trim().length === 0) return [];
  const q = query.trim().toLowerCase();

  const prefixMatches = [];
  const substringMatches = [];

  for (const sym of CLINICAL_SYMPTOMS) {
    const symLower = sym.name.toLowerCase();
    if (symLower.startsWith(q)) {
      prefixMatches.push(sym);
    } else if (symLower.includes(q)) {
      substringMatches.push(sym);
    } else if (sym.keywords && sym.keywords.some(k => k.toLowerCase().startsWith(q) || k.toLowerCase().includes(q))) {
      substringMatches.push(sym);
    }
  }

  const combined = [...prefixMatches, ...substringMatches];
  const seen = new Set();
  const results = [];
  for (const s of combined) {
    if (!seen.has(s.name)) {
      seen.add(s.name);
      results.push(s);
    }
  }

  return results.slice(0, 8);
}

// Helper to analyze symptoms and provide AI recommendations (accepts string or array of symptoms)
export function analyzeSymptoms(input) {
  let text = "";
  if (Array.isArray(input)) {
    text = input.map(s => typeof s === "object" ? (s.name || "") : s).join(" ");
  } else if (typeof input === "string") {
    text = input;
  }
  if (!text || text.trim().length < 2) return { medications: [], advice: [] };
  const lower = text.toLowerCase();

  const matchedMeds = [];
  const matchedAdvice = [];
  const seenMeds = new Set();

  for (const rule of SYMPTOM_RULES) {
    const hit = rule.triggers.some(trig => {
      // Word boundary or simple inclusion
      const regex = new RegExp(`\\b${trig}`, 'i');
      return regex.test(lower);
    });

    if (hit) {
      if (rule.advice && !matchedAdvice.includes(rule.advice)) {
        matchedAdvice.push(rule.advice);
      }
      for (const m of rule.meds) {
        if (!seenMeds.has(m.name)) {
          seenMeds.add(m.name);
          matchedMeds.push(m);
        }
      }
    }
  }

  return {
    medications: matchedMeds.slice(0, 6),
    advice: matchedAdvice
  };
}
