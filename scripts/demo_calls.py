"""FICTIONAL demonstration funding calls.

These are NOT real schemes. They exist only to demonstrate and test the
pipeline when live sources are unreachable. Every record created from them is
stored with is_demo=True, prefixed "[DEMO]" and shown under a visible
"Demonstration data" banner. Dates are generated relative to the seeding day.
"""
from __future__ import annotations

from datetime import date, timedelta


def demo_calls(today: date | None = None) -> list[dict]:
    t = today or date.today()

    def d(n: int) -> str:
        return (t + timedelta(days=n)).strftime("%d-%m-%Y")

    return [
        {"agency": "Demo Agency for Agri Innovation", "code": "DEMO-AGRI",
         "title": "[DEMO] Call for Proposals 2026: AgriTech and Animal Health Innovation Grant",
         "pages": [
             "Call for Proposals 2026 - AgriTech and Animal Health Innovation Grant\n\n"
             "The programme supports startups developing technology solutions for agriculture, livestock, "
             "poultry and animal healthcare, including artificial intelligence, computer vision, IoT and drones. "
             "The objective is to accelerate product development and field validation of working prototypes.\n\n"
             "Eligibility\n"
             "Applicants must be startups incorporated as a Private Limited Company or LLP under the Companies Act. "
             "The startup should be DPIIT recognised and DPIIT recognition is mandatory. "
             "The startup should not be older than 7 years from the date of incorporation. "
             "Applicants must have a working prototype or proof-of-concept at TRL 4 to TRL 7.",
             "Financial Support\n"
             "Grant-in-aid of up to Rs. 50 lakh per project for product development, pilot and field validation. "
             "Project duration: up to 18 months.\n\n"
             "Exclusions\n"
             "Entities that have already received a grant for the same project from another government agency are "
             "not eligible.\n\nDocuments Required\n"
             "Certificate of incorporation, DPIIT recognition certificate, pitch deck, detailed project report, "
             "budget, CV of founders.\n\nImportant Dates\n"
             f"Portal opens on {d(-20)}. Last date for submission of proposals: {d(40)}.\n"
             "Apply online through the demo portal."]},
        {"agency": "Demo Agency for Science", "code": "DEMO-SCI",
         "title": "[DEMO] Core Research Grant 2026 for Academic Institutions",
         "pages": [
             "Core Research Grant 2026\n\nThe scheme supports fundamental and applied research by faculty and "
             "scientists at universities, colleges and research institutions in all areas of science and "
             "engineering, including artificial intelligence, agriculture and biotechnology.\n\nEligibility\n"
             "The Principal Investigator must be a regular faculty member or scientist at a recognised academic "
             "institution or national laboratory. Industry and startups are not eligible to apply directly.\n\n"
             "Financial support of up to Rs. 60 lakh for 3 years.\n"
             f"Last date for online submission: {d(25)}."]},
        {"agency": "Demo Agency for Biotech", "code": "DEMO-BIO",
         "title": "[DEMO] Biotech Ignition Seed Support 2026",
         "pages": [
             "Biotech Ignition Seed Support 2026\n\nSupports startups and individual innovators in biotechnology, "
             "healthcare, diagnostics, medical devices and agri-biotech to establish proof of concept.\n\n"
             "Eligibility\nStartups incorporated under the Companies Act and individual innovators are eligible. "
             "Applicants must apply through a recognised incubator; incubation is mandatory.\n\n"
             "Grant of up to Rs. 50 lakh for 18 months for proof-of-concept and prototype development.\n"
             f"Closing date: {d(12)}."]},
        {"agency": "Demo Agency for Clean Energy", "code": "DEMO-ENERGY",
         "title": "[DEMO] Clean Energy and Battery Storage Challenge 2026",
         "pages": [
             "Clean Energy and Battery Storage Challenge 2026\n\nFor startups and MSMEs working on renewable energy, "
             "battery management systems, energy storage and electric vehicle technologies.\n\nEligibility\n"
             "Startups must be registered under the Companies Act and located in Maharashtra. "
             "Startups should be at MVP or early revenue stage.\n\n"
             "Support of up to Rs. 25 lakh.\nApplications are accepted on a rolling basis throughout the year."]},
        {"agency": "Demo Agency for Urban Innovation", "code": "DEMO-URBAN",
         "title": "[DEMO] Smart Cities Waste and Public Safety Innovation Call 2026",
         "pages": [
             "Smart Cities Waste and Public Safety Innovation Call 2026\n\nInvites startups for solutions in solid "
             "waste segregation, recycling, crowd management, public safety, video analytics and smart city "
             "IoT.\n\nEligibility\nStartups incorporated in India are eligible. The startup should not be older "
             "than 10 years from the date of incorporation.\n\nGrant of up to Rs. 30 lakh for pilot deployment "
             f"with a municipal body.\nLast date: {d(-10)}."]},
        {"agency": "Demo Agency for Industry", "code": "DEMO-IND",
         "title": "[DEMO] Robotics and Industry 4.0 Prototype Fund 2026",
         "pages": [
             "Robotics and Industry 4.0 Prototype Fund 2026\n\nSupports robotics, industrial automation, "
             "manufacturing, drones and Industry 4.0 startups to build prototypes. An academic institution partner "
             "is mandatory for the project.\n\nEligibility\nStartups incorporated under the Companies Act with a "
             "proof of concept.\n\nFunding up to Rs. 40 lakh.\n"
             f"Portal will open on {d(30)}. Last date for submission: {d(75)}."]},
        {"agency": "Demo Agency for Social Innovation", "code": "DEMO-SOC",
         "title": "[DEMO] Women Health and Hygiene Innovation Grant 2026",
         "pages": [
             "Women Health and Hygiene Innovation Grant 2026\n\nFor startups developing affordable menstrual "
             "hygiene, sanitary pad vending and dispensing machines, public health and UPI-enabled access "
             "solutions for women.\n\nEligibility\nStartups incorporated under the Companies Act and DPIIT "
             "recognised startups are eligible; DPIIT recognition is mandatory.\n\nGrant up to Rs. 20 lakh "
             f"for prototype to market.\nLast date for submission of proposals: {d(5)}."]},
        {"agency": "Demo Agency for Agri Innovation", "code": "DEMO-AGRI",
         "title": "[DEMO] Corrigendum: Extension of last date - AgriTech and Animal Health Innovation Grant 2026",
         "amendment": True,
         "pages": [f"Corrigendum. The last date for submission of proposals under the AgriTech and Animal Health "
                   f"Innovation Grant 2026 is extended up to {d(55)}."]},
    ]
