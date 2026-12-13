"""Seed the demo account, categories, medicines, and sample history."""

from datetime import date, timedelta
import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from werkzeug.security import generate_password_hash

from database.db import get_db_connection
from database.init_db import initialize_database


CATEGORY_PRODUCTS = {
    "Antibiotics": [
        ("Amoxicillin 500 mg", "Amoxicillin"), ("Azithromycin 250 mg", "Azithromycin"),
        ("Ciprofloxacin 500 mg", "Ciprofloxacin"), ("Doxycycline 100 mg", "Doxycycline"),
        ("Cefixime 200 mg", "Cefixime"), ("Clavulanate 625 mg", "Amoxicillin + Clavulanate"),
        ("Cephalexin 500 mg", "Cephalexin"), ("Metronidazole 400 mg", "Metronidazole"),
    ],
    "Antifungal": [
        ("Fluconazole 150 mg", "Fluconazole"), ("Clotrimazole 1% Cream", "Clotrimazole"),
        ("Terbinafine 250 mg", "Terbinafine"), ("Itraconazole 100 mg", "Itraconazole"),
        ("Miconazole 2% Cream", "Miconazole"), ("Nystatin Oral Suspension", "Nystatin"),
        ("Ketoconazole 200 mg", "Ketoconazole"),
    ],
    "Antihistamine": [
        ("Cetirizine 10 mg", "Cetirizine"), ("Loratadine 10 mg", "Loratadine"),
        ("Fexofenadine 120 mg", "Fexofenadine"), ("Chlorpheniramine 4 mg", "Chlorpheniramine"),
        ("Levocetirizine 5 mg", "Levocetirizine"), ("Desloratadine 5 mg", "Desloratadine"),
        ("Diphenhydramine 25 mg", "Diphenhydramine"),
    ],
    "Antiviral": [
        ("Acyclovir 400 mg", "Acyclovir"), ("Oseltamivir 75 mg", "Oseltamivir"),
        ("Valacyclovir 500 mg", "Valacyclovir"), ("Tenofovir 300 mg", "Tenofovir"),
        ("Lamivudine 150 mg", "Lamivudine"), ("Remdesivir 100 mg", "Remdesivir"),
        ("Zidovudine 300 mg", "Zidovudine"),
    ],
    "Cardiovascular": [
        ("Amlodipine 5 mg", "Amlodipine"), ("Atorvastatin 10 mg", "Atorvastatin"),
        ("Losartan 50 mg", "Losartan"), ("Metoprolol 50 mg", "Metoprolol"),
        ("Clopidogrel 75 mg", "Clopidogrel"), ("Aspirin 75 mg", "Acetylsalicylic acid"),
        ("Ramipril 5 mg", "Ramipril"), ("Atenolol 50 mg", "Atenolol"),
    ],
    "Dermatological": [
        ("Betamethasone 0.1% Cream", "Betamethasone"), ("Adapalene 0.1% Gel", "Adapalene"),
        ("Mupirocin 2% Ointment", "Mupirocin"), ("Calamine Lotion", "Calamine"),
        ("Hydrocortisone 1% Cream", "Hydrocortisone"), ("Clindamycin 1% Gel", "Clindamycin"),
        ("Permethrin 5% Cream", "Permethrin"),
    ],
    "Diabetes": [
        ("Metformin 500 mg", "Metformin"), ("Glimepiride 2 mg", "Glimepiride"),
        ("Sitagliptin 100 mg", "Sitagliptin"), ("Empagliflozin 10 mg", "Empagliflozin"),
        ("Gliclazide 80 mg", "Gliclazide"), ("Insulin Glargine 100 IU", "Insulin Glargine"),
        ("Vildagliptin 50 mg", "Vildagliptin"),
    ],
    "Endocrine": [
        ("Levothyroxine 50 mcg", "Levothyroxine"), ("Prednisolone 5 mg", "Prednisolone"),
        ("Hydrocortisone 10 mg", "Hydrocortisone"), ("Methimazole 5 mg", "Methimazole"),
        ("Dexamethasone 4 mg", "Dexamethasone"), ("Thyroxine 100 mcg", "Levothyroxine"),
        ("Cabergoline 0.5 mg", "Cabergoline"),
    ],
    "Gastrointestinal": [
        ("Omeprazole 20 mg", "Omeprazole"), ("Pantoprazole 40 mg", "Pantoprazole"),
        ("Ondansetron 4 mg", "Ondansetron"), ("Domperidone 10 mg", "Domperidone"),
        ("Loperamide 2 mg", "Loperamide"), ("Famotidine 20 mg", "Famotidine"),
        ("Lactulose 10 g", "Lactulose"),
    ],
    "Neurological": [
        ("Levetiracetam 500 mg", "Levetiracetam"), ("Gabapentin 300 mg", "Gabapentin"),
        ("Carbamazepine 200 mg", "Carbamazepine"), ("Donepezil 5 mg", "Donepezil"),
        ("Pregabalin 75 mg", "Pregabalin"), ("Phenytoin 100 mg", "Phenytoin"),
        ("Topiramate 25 mg", "Topiramate"),
    ],
    "Oncology": [
        ("Tamoxifen 20 mg", "Tamoxifen"), ("Imatinib 400 mg", "Imatinib"),
        ("Methotrexate 2.5 mg", "Methotrexate"), ("Anastrozole 1 mg", "Anastrozole"),
        ("Capecitabine 500 mg", "Capecitabine"), ("Letrozole 2.5 mg", "Letrozole"),
        ("Cyclophosphamide 50 mg", "Cyclophosphamide"),
    ],
    "Pain Relief": [
        ("Paracetamol 500 mg", "Paracetamol"), ("Ibuprofen 400 mg", "Ibuprofen"),
        ("Diclofenac 50 mg", "Diclofenac"), ("Naproxen 250 mg", "Naproxen"),
        ("Tramadol 50 mg", "Tramadol"), ("Mefenamic Acid 500 mg", "Mefenamic acid"),
        ("Aceclofenac 100 mg", "Aceclofenac"), ("Paracetamol 650 mg", "Paracetamol"),
    ],
    "Psychiatric": [
        ("Sertraline 50 mg", "Sertraline"), ("Fluoxetine 20 mg", "Fluoxetine"),
        ("Escitalopram 10 mg", "Escitalopram"), ("Quetiapine 25 mg", "Quetiapine"),
        ("Olanzapine 5 mg", "Olanzapine"), ("Lithium Carbonate 300 mg", "Lithium carbonate"),
        ("Venlafaxine 75 mg", "Venlafaxine"),
    ],
    "Respiratory": [
        ("Salbutamol 2 mg", "Salbutamol"), ("Montelukast 10 mg", "Montelukast"),
        ("Budesonide 200 mcg Inhaler", "Budesonide"), ("Ambroxol 30 mg", "Ambroxol"),
        ("Theophylline 200 mg", "Theophylline"), ("Dextromethorphan 15 mg", "Dextromethorphan"),
        ("Ipratropium 20 mcg Inhaler", "Ipratropium"),
    ],
    "Supplements": [
        ("Vitamin D3 1000 IU", "Cholecalciferol"), ("Vitamin B Complex", "B vitamins"),
        ("Ferrous Sulfate 325 mg", "Ferrous sulfate"), ("Calcium 500 mg", "Calcium carbonate"),
        ("Zinc 20 mg", "Zinc"), ("Folic Acid 5 mg", "Folic acid"),
        ("Omega-3 1000 mg", "Fish oil"),
    ],
    "Urological": [
        ("Tamsulosin 0.4 mg", "Tamsulosin"), ("Finasteride 5 mg", "Finasteride"),
        ("Solifenacin 5 mg", "Solifenacin"), ("Sildenafil 50 mg", "Sildenafil"),
        ("Nitrofurantoin 100 mg", "Nitrofurantoin"), ("Oxybutynin 5 mg", "Oxybutynin"),
        ("Dutasteride 0.5 mg", "Dutasteride"),
    ],
}

MANUFACTURERS = [
    "Cipla", "Sun Pharma", "Dr. Reddy's Laboratories", "Lupin",
    "Torrent Pharmaceuticals", "Zydus Lifesciences", "Burroughs Wellcome",
    "Abbott", "Pfizer", "GSK",
]
CATEGORY_COUNTS = {name: 7 for name in CATEGORY_PRODUCTS}
CATEGORY_COUNTS["Antibiotics"] = 8


def seed_database():
    initialize_database()
    today = date.today()
    medicines = []
    sequence = 1
    for category, products in CATEGORY_PRODUCTS.items():
        for name, generic_name in products[:CATEGORY_COUNTS[category]]:
            mfg_date = today - timedelta(days=180 + sequence % 400)
            expiry_date = today + timedelta(days=365 + sequence % 900)
            medicines.append(
                (
                    name,
                    generic_name,
                    f"MV{sequence:08d}",
                    MANUFACTURERS[(sequence - 1) % len(MANUFACTURERS)],
                    category,
                    mfg_date.isoformat(),
                    expiry_date.isoformat(),
                    f"890{sequence:010d}",
                    "genuine",
                )
            )
            sequence += 1
    for category in ("Cardiovascular", "Pain Relief"):
        name, generic_name = CATEGORY_PRODUCTS[category][7]
        mfg_date = today - timedelta(days=180 + sequence % 400)
        expiry_date = today + timedelta(days=365 + sequence % 900)
        medicines.append(
            (
                name,
                generic_name,
                f"MV{sequence:08d}",
                MANUFACTURERS[(sequence - 1) % len(MANUFACTURERS)],
                category,
                mfg_date.isoformat(),
                expiry_date.isoformat(),
                f"890{sequence:010d}",
                "genuine",
            )
        )
        sequence += 1

    with get_db_connection() as connection:
        connection.executemany(
            "INSERT OR IGNORE INTO categories (name) VALUES (?)",
            [(name,) for name in CATEGORY_PRODUCTS],
        )
        admin_password = os.environ.get("MEDIVERIFY_DEMO_ADMIN_PASSWORD", "").strip()
        if admin_password:
            connection.execute(
                """INSERT OR IGNORE INTO users (username, email, password_hash, role)
                   VALUES (?, ?, ?, ?)""",
                (
                    "admin",
                    "admin@mediverify.local",
                    generate_password_hash(admin_password),
                    "admin",
                ),
            )
        connection.executemany(
            """INSERT OR IGNORE INTO medicines
               (name, generic_name, batch_number, manufacturer, category,
                mfg_date, expiry_date, barcode, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            medicines,
        )
        admin = connection.execute(
            "SELECT id FROM users WHERE email = ?", ("admin@mediverify.local",)
        ).fetchone()
        count = connection.execute("SELECT COUNT(*) AS count FROM verifications").fetchone()["count"]
        if count == 0 and admin:
            samples = [
                ("Amoxicillin 500 mg", "MV00000001", "Cipla", "genuine", "success", 98.0, 94.0, "genuine"),
                ("Unverified Pain Tablet", "XK00091", "Unknown Labs", "suspicious", "warning", 48.0, 65.0, "suspicious"),
                ("Counterfeit Sample Product", "FAKE0001", "Unlisted Manufacturer", "fake", "danger", 93.0, 90.0, "fake"),
            ]
            connection.executemany(
                """INSERT INTO verifications
                   (user_id, medicine_name, batch_number, manufacturer, expiry_date,
                    result, severity, confidence, ocr_confidence, ai_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        admin["id"], name, batch, manufacturer, (today + timedelta(days=600)).isoformat(),
                        result, severity, confidence, ocr_confidence, ai_status,
                    )
                    for name, batch, manufacturer, result, severity, confidence, ocr_confidence, ai_status in samples
                ],
            )
    if admin_password:
        print(f"Seeded {len(medicines)} sample medicines and configured the demo administrator.")
    else:
        print(
            f"Seeded {len(medicines)} sample medicines. "
            "Set MEDIVERIFY_DEMO_ADMIN_PASSWORD before seeding to create an administrator."
        )


if __name__ == "__main__":
    seed_database()
