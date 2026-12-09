# Local schema files

This project intentionally does not bundle regulatory schemas.

To use XSD validation:
1. Obtain the correct schema package from the relevant regulator or standards organization.
2. Review its licence and redistribution terms.
3. Keep the complete schema package, including imported or included files, together in a local folder.
4. In the application, select the relevant XSD file.
5. Confirm that the selected schema matches the XML document, eCTD version, and region.

One XSD does not validate every eCTD XML document. Regional Module 1 schemas and the harmonized backbone have different purposes and may use different technical artifacts.

Official starting points:
- ICH eCTD v3.2.2: https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v3-2-2-specification-and-related-files/
- ICH eCTD v4.0: https://ich.org/guidelines-products/estri/ich-electronic-common-technical-document-ectd-v4-0/
- FDA eCTD standards: https://www.fda.gov/drugs/electronic-regulatory-submission-and-review
