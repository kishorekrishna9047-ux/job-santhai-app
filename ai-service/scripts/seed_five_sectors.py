"""Idempotent seed script adding 30 demo job listings across 5 additional sectors.

Sectors added (6 jobs each):
1. Healthcare
2. Manufacturing
3. Logistics and Transportation
4. Hospitality and Food Services
5. Sales and Retail

Note: These are demonstration job listings for local demo/testing, not live verified vacancies.
Safe to run multiple times: never drops tables, never deletes existing jobs or applications.
"""

from __future__ import annotations

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.job import Job

SECTOR_DEMO_JOBS: list[dict] = [
    # 1. Healthcare (6)
    {
        "title": "Staff Nurse",
        "company": "Cauvery Care Hospital (Demo)",
        "role_keywords": "nurse, staff nurse, healthcare, patient care",
        "city": "Trichy",
        "required_skills": "Patient Care, Vital Monitoring, First Aid, Tamil",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 18000,
        "salary_max": 26000,
        "job_type": "full-time",
        "description": "[Demo - Healthcare] General ward nursing, patient vitals, and medication support. Qualification: B.Sc Nursing / GNM. Vacancies: 4. Posted: 2026-12-15. Deadline: 2027-01-31. Status: Active.",
    },
    {
        "title": "Medical Lab Technician",
        "company": "Meenakshi Diagnostics (Demo)",
        "role_keywords": "lab technician, medical lab, healthcare, pathology",
        "city": "Madurai",
        "required_skills": "Sample Collection, Hematology, Biochemistry, Lab Equipment",
        "min_experience": "0-2 years",
        "shift": "full-time",
        "salary_min": 15000,
        "salary_max": 22000,
        "job_type": "full-time",
        "description": "[Demo - Healthcare] Conduct routine blood and diagnostic lab tests. Qualification: DMLT. Vacancies: 2. Posted: 2026-12-16. Deadline: 2027-01-31. Status: Active.",
    },
    {
        "title": "Retail Pharmacist",
        "company": "Kovai Health Pharmacy (Demo)",
        "role_keywords": "pharmacist, pharmacy, healthcare, medicine",
        "city": "Coimbatore",
        "required_skills": "Dispensing, Inventory, Prescription Check, Billing",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 17000,
        "salary_max": 24000,
        "job_type": "full-time",
        "description": "[Demo - Healthcare] Dispense prescribed medicines and manage pharmacy stock. Qualification: D.Pharm / B.Pharm. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Hospital Front Desk Receptionist",
        "company": "Marina Specialty Clinic (Demo)",
        "role_keywords": "receptionist, front desk, hospital, healthcare",
        "city": "Chennai",
        "required_skills": "Appointment Scheduling, Tamil, English, MS Office",
        "min_experience": "Fresher",
        "shift": "full-time",
        "salary_min": 13000,
        "salary_max": 18000,
        "job_type": "fresher",
        "description": "[Demo - Healthcare] Manage outpatient registration and billing desk. Qualification: Any Degree. Vacancies: 2. Posted: 2026-12-17. Deadline: 2027-01-25. Status: Active.",
    },
    {
        "title": "Physiotherapy Assistant",
        "company": "Salem Ortho Rehab (Demo)",
        "role_keywords": "physiotherapy, rehab, healthcare, assistant",
        "city": "Salem",
        "required_skills": "Patient Support, Exercise Therapy, Equipment Setup, Tamil",
        "min_experience": "0-1 years",
        "shift": "part-time",
        "salary_min": 11000,
        "salary_max": 16000,
        "job_type": "part-time",
        "description": "[Demo - Healthcare] Assist senior physiotherapists with patient sessions. Qualification: BPT / Diploma. Vacancies: 2. Posted: 2026-12-18. Deadline: 2027-02-05. Status: Active.",
    },
    {
        "title": "Ward Care Coordinator",
        "company": "Amaravathi Medical Centre (Demo)",
        "role_keywords": "ward coordinator, healthcare, hospital administration",
        "city": "Karur",
        "required_skills": "Patient Coordination, Documentation, Communication, Tamil",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 14000,
        "salary_max": 19000,
        "job_type": "full-time",
        "description": "[Demo - Healthcare] Coordinate inpatient admissions and ward records. Qualification: Graduate. Vacancies: 2. Posted: 2026-12-18. Deadline: 2027-01-30. Status: Active.",
    },

    # 2. Manufacturing (6)
    {
        "title": "CNC Machine Operator",
        "company": "Trichy Precision Gears (Demo)",
        "role_keywords": "cnc operator, machine operator, manufacturing, production",
        "city": "Trichy",
        "required_skills": "CNC Turning, Vernier Caliper, Blueprint Reading, Safety",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 17000,
        "salary_max": 24000,
        "job_type": "full-time",
        "description": "[Demo - Manufacturing] Operate CNC turning/milling machines and inspect tolerances. Qualification: ITI / Diploma Mechanical. Vacancies: 5. Posted: 2026-12-15. Deadline: 2027-02-15. Status: Active.",
    },
    {
        "title": "Quality Control Inspector",
        "company": "Kongu Auto Components (Demo)",
        "role_keywords": "quality inspector, qc, manufacturing, testing",
        "city": "Coimbatore",
        "required_skills": "Quality Inspection, Micrometer, Gauges, Reporting",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 16000,
        "salary_max": 22000,
        "job_type": "full-time",
        "description": "[Demo - Manufacturing] Perform incoming and final dimensional quality checks. Qualification: Diploma Mechanical. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-01. Status: Active.",
    },
    {
        "title": "Industrial Electrician",
        "company": "Chennai Industrial Works (Demo)",
        "role_keywords": "electrician, industrial electrician, manufacturing, maintenance",
        "city": "Chennai",
        "required_skills": "3-Phase Wiring, Panel Maintenance, Troubleshooting, Safety",
        "min_experience": "2-4 years",
        "shift": "full-time",
        "salary_min": 19000,
        "salary_max": 26000,
        "job_type": "full-time",
        "description": "[Demo - Manufacturing] Maintain factory electrical panels, motors, and wiring. Qualification: ITI Electrician + Wireman Licence. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Production Line Supervisor",
        "company": "Salem Steel Fabrication (Demo)",
        "role_keywords": "production supervisor, manufacturing, factory supervisor",
        "city": "Salem",
        "required_skills": "Shift Planning, Team Management, Lean Basics, Safety",
        "min_experience": "2-5 years",
        "shift": "full-time",
        "salary_min": 21000,
        "salary_max": 29000,
        "job_type": "full-time",
        "description": "[Demo - Manufacturing] Supervise daily production targets and shift operators. Qualification: Diploma / B.E. Vacancies: 2. Posted: 2026-12-17. Deadline: 2027-02-12. Status: Active.",
    },
    {
        "title": "Assembly Line Technician",
        "company": "Vaigai Appliance Assembly (Demo)",
        "role_keywords": "assembly technician, manufacturing, helper",
        "city": "Madurai",
        "required_skills": "Hand Tools, Assembly, Packaging, Quality Check",
        "min_experience": "Fresher",
        "shift": "full-time",
        "salary_min": 12000,
        "salary_max": 16000,
        "job_type": "fresher",
        "description": "[Demo - Manufacturing] Assemble home appliance sub-units on the production line. Qualification: 12th / ITI. Vacancies: 6. Posted: 2026-12-18. Deadline: 2027-01-31. Status: Active.",
    },
    {
        "title": "Textile Loom Maintenance Fitter",
        "company": "Karur Spinners Pvt Ltd (Demo)",
        "role_keywords": "fitter, mechanic, manufacturing, textile",
        "city": "Karur",
        "required_skills": "Loom Maintenance, Mechanical Repair, Welding, Safety",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 15000,
        "salary_max": 21000,
        "job_type": "full-time",
        "description": "[Demo - Manufacturing] Preventive maintenance of power looms and motors. Qualification: ITI Fitter. Vacancies: 3. Posted: 2026-12-18. Deadline: 2027-02-05. Status: Active.",
    },

    # 3. Logistics and Transportation (6)
    {
        "title": "Delivery Van Driver",
        "company": "Rockfort Express Logistics (Demo)",
        "role_keywords": "driver, van driver, delivery driver, logistics, transportation",
        "city": "Trichy",
        "required_skills": "Driving, LMV, Route Knowledge, Tamil",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 17000,
        "salary_max": 23000,
        "job_type": "full-time",
        "description": "[Demo - Logistics] Timely parcel pickup and delivery across Trichy city routes. Qualification: 10th Pass + Valid LMV Licence. Vacancies: 4. Posted: 2026-12-15. Deadline: 2027-02-15. Status: Active.",
    },
    {
        "title": "Heavy Vehicle Driver",
        "company": "Coromandel Freight Carriers (Demo)",
        "role_keywords": "driver, heavy vehicle driver, hmv driver, truck driver, logistics",
        "city": "Chennai",
        "required_skills": "Driving, HMV, Highway Safety, Logbook",
        "min_experience": "2-5 years",
        "shift": "full-time",
        "salary_min": 22000,
        "salary_max": 30000,
        "job_type": "full-time",
        "description": "[Demo - Logistics] Inter-city cargo transport between Chennai and Coimbatore. Qualification: Valid HMV Licence. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-20. Status: Active.",
    },
    {
        "title": "Warehouse Inventory Executive",
        "company": "Coimbatore Supply Hub (Demo)",
        "role_keywords": "warehouse executive, inventory, logistics, storekeeper",
        "city": "Coimbatore",
        "required_skills": "Stock Audit, Barcode Scanning, Excel, Dispatch",
        "min_experience": "0-2 years",
        "shift": "full-time",
        "salary_min": 15000,
        "salary_max": 21000,
        "job_type": "full-time",
        "description": "[Demo - Logistics] Manage inward/outward warehouse stock and dispatch records. Qualification: Any Graduate. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-01. Status: Active.",
    },
    {
        "title": "Fleet & Dispatch Coordinator",
        "company": "Madurai Cargo Movers (Demo)",
        "role_keywords": "fleet coordinator, dispatch, logistics, transportation",
        "city": "Madurai",
        "required_skills": "Trip Scheduling, GPS Tracking, Tamil, Communication",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 16000,
        "salary_max": 22000,
        "job_type": "full-time",
        "description": "[Demo - Logistics] Schedule daily vehicle trips and coordinate with drivers. Qualification: Graduate. Vacancies: 2. Posted: 2026-12-17. Deadline: 2027-02-05. Status: Active.",
    },
    {
        "title": "Forklift Operator",
        "company": "Salem Cold Storage (Demo)",
        "role_keywords": "forklift operator, warehouse, logistics",
        "city": "Salem",
        "required_skills": "Forklift Operation, Pallet Stacking, Safety, LMV",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 16000,
        "salary_max": 21000,
        "job_type": "full-time",
        "description": "[Demo - Logistics] Load and stack pallets inside temperature-controlled warehouse. Qualification: Forklift Certificate. Vacancies: 2. Posted: 2026-12-18. Deadline: 2027-01-31. Status: Active.",
    },
    {
        "title": "Part-Time Two-Wheeler Delivery Rider",
        "company": "Karur Quick Parcel (Demo)",
        "role_keywords": "delivery, rider, driver, logistics",
        "city": "Karur",
        "required_skills": "Two Wheeler, Smartphone, Route Navigation, Tamil",
        "min_experience": "Fresher",
        "shift": "part-time",
        "salary_min": 10000,
        "salary_max": 15000,
        "job_type": "part-time",
        "description": "[Demo - Logistics] Local last-mile parcel delivery within Karur town. Qualification: Valid Two-Wheeler Licence. Vacancies: 5. Posted: 2026-12-18. Deadline: 2027-02-10. Status: Active.",
    },

    # 4. Hospitality and Food Services (6)
    {
        "title": "South Indian Cook",
        "company": "Kaveri Heritage Kitchen (Demo)",
        "role_keywords": "cook, chef, cooking, hospitality, food services",
        "city": "Trichy",
        "required_skills": "Cooking, South Indian Cuisine, Hygiene, Kitchen Prep",
        "min_experience": "1-4 years",
        "shift": "full-time",
        "salary_min": 16000,
        "salary_max": 24000,
        "job_type": "full-time",
        "description": "[Demo - Hospitality] Prepare breakfast and lunch menu items with high hygiene standards. Qualification: Culinary Experience. Vacancies: 3. Posted: 2026-12-15. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Hotel Front Office Executive",
        "company": "Marina Bay Residency (Demo)",
        "role_keywords": "receptionist, front office, hotel, hospitality",
        "city": "Chennai",
        "required_skills": "Guest Check-in, English, Tamil, Reservation Software",
        "min_experience": "0-2 years",
        "shift": "full-time",
        "salary_min": 15000,
        "salary_max": 22000,
        "job_type": "full-time",
        "description": "[Demo - Hospitality] Handle hotel guest check-in, billing, and reservations. Qualification: BHM / Graduate. Vacancies: 2. Posted: 2026-12-16. Deadline: 2027-02-01. Status: Active.",
    },
    {
        "title": "Restaurant Steward / Captain",
        "company": "Nilgiri Spice Bistro (Demo)",
        "role_keywords": "restaurant captain, steward, hospitality, food services",
        "city": "Coimbatore",
        "required_skills": "Table Service, Order Taking, Customer Care, POS Billing",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 14000,
        "salary_max": 19000,
        "job_type": "full-time",
        "description": "[Demo - Hospitality] Manage dining floor service and coordinate with kitchen staff. Qualification: 12th / Hospitality Diploma. Vacancies: 3. Posted: 2026-12-16. Deadline: 2027-02-05. Status: Active.",
    },
    {
        "title": "Housekeeping Supervisor",
        "company": "Temple City Inn (Demo)",
        "role_keywords": "housekeeping, supervisor, hotel, hospitality",
        "city": "Madurai",
        "required_skills": "Room Inspection, Staff Scheduling, Hygiene, Inventory",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 14000,
        "salary_max": 20000,
        "job_type": "full-time",
        "description": "[Demo - Hospitality] Supervise room readiness and housekeeping team standards. Qualification: 12th / Diploma. Vacancies: 2. Posted: 2026-12-17. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Bakery & Pastry Assistant",
        "company": "Yercaud Bakehouse (Demo)",
        "role_keywords": "bakery, cook, chef, hospitality, food services",
        "city": "Salem",
        "required_skills": "Baking, Dough Prep, Oven Handling, Hygiene",
        "min_experience": "Fresher",
        "shift": "full-time",
        "salary_min": 11000,
        "salary_max": 15000,
        "job_type": "fresher",
        "description": "[Demo - Hospitality] Assist head baker with breads, cakes, and counter display. Qualification: 10th/12th. Vacancies: 3. Posted: 2026-12-18. Deadline: 2027-01-31. Status: Active.",
    },
    {
        "title": "Part-Time Catering Kitchen Helper",
        "company": "Karur Annapoorna Catering (Demo)",
        "role_keywords": "kitchen helper, cook, catering, hospitality",
        "city": "Karur",
        "required_skills": "Vegetable Prep, Kitchen Cleaning, Teamwork, Tamil",
        "min_experience": "Fresher",
        "shift": "part-time",
        "salary_min": 9000,
        "salary_max": 13000,
        "job_type": "part-time",
        "description": "[Demo - Hospitality] Support event catering prep and kitchen hygiene. Qualification: 8th/10th Pass. Vacancies: 4. Posted: 2026-12-18. Deadline: 2027-02-15. Status: Active.",
    },

    # 5. Sales and Retail (6)
    {
        "title": "Retail Store Sales Associate",
        "company": "Trichy Lifestyle Mart (Demo)",
        "role_keywords": "retail associate, sales, showroom, retail",
        "city": "Trichy",
        "required_skills": "Customer Assistance, Billing, Stock Display, Tamil",
        "min_experience": "Fresher",
        "shift": "full-time",
        "salary_min": 13000,
        "salary_max": 18000,
        "job_type": "fresher",
        "description": "[Demo - Sales & Retail] Assist shoppers on the floor and manage rack replenishment. Qualification: 12th / Graduate. Vacancies: 5. Posted: 2026-12-15. Deadline: 2027-02-15. Status: Active.",
    },
    {
        "title": "Showroom Cashier",
        "company": "Chennai Gold & Silks (Demo)",
        "role_keywords": "cashier, billing, retail, sales",
        "city": "Chennai",
        "required_skills": "POS Billing, Cash Handling, UPI Reconciliation, Tally",
        "min_experience": "0-2 years",
        "shift": "full-time",
        "salary_min": 15000,
        "salary_max": 20000,
        "job_type": "full-time",
        "description": "[Demo - Sales & Retail] Operate retail POS counter and daily cash closing. Qualification: B.Com / Graduate. Vacancies: 2. Posted: 2026-12-16. Deadline: 2027-02-01. Status: Active.",
    },
    {
        "title": "Field Sales Executive",
        "company": "Kovai FMCG Distributors (Demo)",
        "role_keywords": "sales executive, field sales, marketing, retail",
        "city": "Coimbatore",
        "required_skills": "B2B Sales, Retail Visits, Negotiation, Two Wheeler",
        "min_experience": "1-3 years",
        "shift": "full-time",
        "salary_min": 18000,
        "salary_max": 26000,
        "job_type": "full-time",
        "description": "[Demo - Sales & Retail] Visit retail outlets in Coimbatore and achieve monthly order targets. Qualification: Graduate + Two-Wheeler. Vacancies: 4. Posted: 2026-12-16. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Part-Time Supermarket Billing Associate",
        "company": "Madurai Fresh Bazaar (Demo)",
        "role_keywords": "cashier, retail, supermarket, sales",
        "city": "Madurai",
        "required_skills": "Barcode Billing, Customer Service, Tamil",
        "min_experience": "Fresher",
        "shift": "part-time",
        "salary_min": 8500,
        "salary_max": 12000,
        "job_type": "part-time",
        "description": "[Demo - Sales & Retail] Evening shift supermarket checkout billing. Qualification: 12th Pass. Vacancies: 4. Posted: 2026-12-17. Deadline: 2027-02-05. Status: Active.",
    },
    {
        "title": "Electronics Showroom Advisor",
        "company": "Salem Digital Plaza (Demo)",
        "role_keywords": "sales executive, retail, electronics sales",
        "city": "Salem",
        "required_skills": "Product Demo, Sales, Communication, Tamil",
        "min_experience": "0-2 years",
        "shift": "full-time",
        "salary_min": 14000,
        "salary_max": 21000,
        "job_type": "full-time",
        "description": "[Demo - Sales & Retail] Demonstrate home electronics and assist customers with EMI options. Qualification: Graduate. Vacancies: 3. Posted: 2026-12-18. Deadline: 2027-02-10. Status: Active.",
    },
    {
        "title": "Store Inventory & Merchandising Coordinator",
        "company": "Karur Home Furnishing Mart (Demo)",
        "role_keywords": "retail, inventory, merchandiser, sales",
        "city": "Karur",
        "required_skills": "Visual Merchandising, Stock Count, Excel, Tamil",
        "min_experience": "1-2 years",
        "shift": "full-time",
        "salary_min": 14000,
        "salary_max": 19000,
        "job_type": "full-time",
        "description": "[Demo - Sales & Retail] Arrange store displays and track SKU inventory. Qualification: Graduate. Vacancies: 2. Posted: 2026-12-18. Deadline: 2027-02-15. Status: Active.",
    },
]


def seed_five_sectors() -> dict[str, int]:
    db = SessionLocal()
    inserted = 0
    skipped = 0
    try:
        existing = {
            (row[0].strip().lower(), row[1].strip().lower(), row[2].strip().lower())
            for row in db.execute(select(Job.title, Job.company, Job.city)).all()
        }
        for item in SECTOR_DEMO_JOBS:
            key = (
                item["title"].strip().lower(),
                item["company"].strip().lower(),
                item["city"].strip().lower(),
            )
            if key in existing:
                skipped += 1
                continue
            db.add(Job(**item))
            existing.add(key)
            inserted += 1
        db.commit()
        total = db.query(Job).count()
        return {"inserted": inserted, "skipped": skipped, "total_jobs": total}
    finally:
        db.close()


if __name__ == "__main__":
    result = seed_five_sectors()
    print(f"Seed complete: {result}")
