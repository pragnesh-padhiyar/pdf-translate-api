"""
Test script — Generates a sample multipage Gujarati PDF.

This verifies:
  ✓ Font embedding (NotoSansGujarati)
  ✓ Multipage output with proper page breaks
  ✓ Gujarati script rendering
  ✓ Paragraph formatting
  ✓ Empty page handling
  ✓ Page numbering (footer)
  ✓ HTML entity escaping

Usage:
  cd ai-service
  pip install weasyprint
  python test_pdf_builder.py

Output:
  → storage/results/test_gujarati_output.pdf
"""

import sys
import os

# Add the ai-service directory to Python's module path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import settings
from pipeline.pdf_builder import build_translated_pdf


def main():
    # Simulated translated chunks — 5 pages of Gujarati content
    test_chunks = [
        # Page 1: Title / intro paragraph
        {
            "page": 1,
            "chunk_index": 0,
            "translated": (
                "ગુજરાતી ભાષામાં અનુવાદ — પરીક્ષણ દસ્તાવેજ"
            ),
        },
        {
            "page": 1,
            "chunk_index": 1,
            "translated": (
                "આ એક પરીક્ષણ દસ્તાવેજ છે જે PDF બિલ્ડર મોડ્યુલની કાર્યક્ષમતા ચકાસવા માટે બનાવવામાં આવ્યો છે. "
                "આ દસ્તાવેજ ગુજરાતી ફોન્ટ એમ્બેડિંગ, બહુ-પૃષ્ઠ આઉટપુટ, અને યોગ્ય ટેક્સ્ટ ફોર્મેટિંગ ચકાસે છે."
            ),
        },
        {
            "page": 1,
            "chunk_index": 2,
            "translated": (
                "IndicTrans2 એ AI4Bharat દ્વારા વિકસાવવામાં આવેલું ઓપન-સોર્સ મલ્ટીલિંગ્વલ ન્યુરલ મશીન ટ્રાન્સલેશન મોડેલ છે. "
                "તે 200 મિલિયન પેરામીટર્સ ધરાવે છે અને ભારતીય ભાષાઓ માટે ખાસ ઑપ્ટિમાઇઝ કરેલ છે."
            ),
        },

        # Page 2: Technical content
        {
            "page": 2,
            "chunk_index": 0,
            "translated": (
                "ટેકનિકલ વિગતો:\n\n"
                "PDF એક્સ્ટ્રેક્શન pdfplumber લાઇબ્રેરી દ્વારા કરવામાં આવે છે, જે ડિજિટલ PDF ફાઇલોમાંથી ટેક્સ્ટ કાઢવા માટે ઉપયોગમાં લેવાય છે. "
                "સ્કેન કરેલ PDF માટે Tesseract OCR નો ઉપયોગ થાય છે.\n\n"
                "ટેક્સ્ટ ચંકિંગ સિમેન્ટિક સ્તરે કરવામાં આવે છે — ફકરા, વાક્ય, અને ક્લોઝ સ્તરે ટેક્સ્ટ વિભાજિત થાય છે. "
                "દરેક ચંક મોડેલના ટોકન બજેટમાં ફિટ થવાની ખાતરી આપવામાં આવે છે."
            ),
        },

        # Page 3: Numbers and mixed content
        {
            "page": 3,
            "chunk_index": 0,
            "translated": (
                "સંખ્યાત્મક ડેટા પરીક્ષણ:\n\n"
                "૧. પ્રથમ બાબત — PDF ફાઇલમાંથી ટેક્સ્ટ એક્સ્ટ્રેક્ટ કરો\n"
                "૨. બીજી બાબત — ટેક્સ્ટને ચંકમાં વિભાજિત કરો\n"
                "૩. ત્રીજી બાબત — IndicTrans2 મોડેલ દ્વારા અનુવાદ કરો\n"
                "૪. ચોથી બાબત — અનુવાદિત ગુજરાતી PDF જનરેટ કરો\n"
                "૫. પાંચમી બાબત — આઉટપુટ PDF ડાઉનલોડ કરો"
            ),
        },
        {
            "page": 3,
            "chunk_index": 1,
            "translated": (
                "વિશેષ અક્ષરો પરીક્ષણ: "
                "અં, અઃ, ક્ષ, જ્ઞ, શ્ર, ત્ર, દ્ધ, ત્ત, દ્દ, ક્ક"
            ),
        },

        # Page 4: Empty page (tests empty page handling)
        {
            "page": 4,
            "chunk_index": 0,
            "text": "",
        },

        # Page 5: Long content to test page flow
        {
            "page": 5,
            "chunk_index": 0,
            "translated": (
                "સારાંશ અને ભાવિ કાર્ય:\n\n"
                "આ પ્રોજેક્ટ ગુજરાતી ભાષામાં PDF અનુવાદન માટેનું એક સંપૂર્ણ ઓપન-સોર્સ સમાધાન છે. "
                "FastAPI બેકએન્ડ, Next.js ફ્રન્ટએન્ડ, અને IndicTrans2 AI મોડેલનો ઉપયોગ કરીને, "
                "આ સિસ્ટમ મોટી PDF ફાઇલોનું ઝડપી અને ચોક્કસ અનુવાદ કરી શકે છે.\n\n"
                "ભાવિ યોજનાઓ:\n\n"
                "• Redis અને Celery દ્વારા બેકગ્રાઉન્ડ જોબ મેનેજમેન્ટ\n"
                "• Oracle Cloud ફ્રી ટિયર VM પર ડિપ્લોયમેન્ટ\n"
                "• Vercel પર ફ્રન્ટએન્ડ ડિપ્લોયમેન્ટ\n"
                "• બહુભાષી સપોર્ટ (હિન્દી, તમિલ, તેલુગુ, બંગાળી)\n"
                "• OCR ચોક્કસતા સુધારણા\n"
                "• PDF લેઆઉટ સંરક્ષણ (ટેબલ, છબીઓ)\n\n"
                "આભાર — આ દસ્તાવેજ સફળતાપૂર્વક જનરેટ થયો છે!"
            ),
        },
        {
            "page": 5,
            "chunk_index": 1,
            "translated": (
                "HTML એન્ટિટી એસ્કેપિંગ પરીક્ષણ: "
                'આ <script>alert("test")</script> સુરક્ષિત હોવું જોઈએ & ખાસ અક્ષરો "ટેસ્ટ" < > કામ કરવું જોઈએ.'
            ),
        },
    ]

    output_path = str(settings.RESULT_DIR / "test_gujarati_output.pdf")

    print("=" * 60)
    print("PDF Builder Test — Multipage Gujarati PDF Generation")
    print("=" * 60)
    print(f"  Chunks: {len(test_chunks)}")
    print(f"  Pages:  5 (including 1 empty page)")
    print(f"  Output: {output_path}")
    print()

    build_translated_pdf(test_chunks, output_path)

    print()
    print("=" * 60)
    print("✅ Test complete! Check the output file:")
    print(f"  {output_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
