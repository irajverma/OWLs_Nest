# PROJECT_BRIEF.md — OWL's Nest

---

## 1. Product Name and Vision

**Name:** OWL's Nest

**Long-term vision:** A global nutrition intelligence platform that helps consumers understand packaged foods and make informed food choices.

**Core promise:** Transparent, honest, traceable nutrition assessment — never hiding missing data, never inventing facts.

---

## 2. The Problem

Consumers struggle to interpret packaged food labels:
- Nutrition information is presented inconsistently across countries.
- Ingredient lists are complex and difficult to parse.
- Allergen declarations vary in format and reliability.
- No single tool provides a clear, honest assessment of food quality with explicit data-quality transparency.

---

## 3. Target Audience

**Initial target:** Health-conscious consumers who want to understand what they are eating when buying packaged food.

**Long-term targets:**
- Parents managing children's diets.
- Individuals with specific dietary needs or allergen sensitivities.
- Consumers in markets with growing health awareness.

**Launch market:** Not yet decided. Architecture must support international expansion from day one.

---

## 4. MVP Scope — First Release

The first release is a **barcode-based packaged food scanner** with the following features:

| # | Feature | Description |
|---|---|---|
| 1 | Camera barcode scanning | Scan product barcodes using the device camera |
| 2 | Manual barcode entry | Type a barcode when scanning is unavailable |
| 3 | Product lookup | Retrieve product data from Open Food Facts |
| 4 | Product identity | Product name, brand, and product image |
| 5 | Nutrition facts | Per 100g/100ml values for core macronutrients |
| 6 | Ingredients and allergens | Ingredient list and allergen declarations |
| 7 | Nutrition scoring | Transparent proprietary nutrition assessment (versioned) |
| 8 | Missing-data handling | Explicit, honest UI for products with incomplete data |

---

## 5. Out of Scope for First Release

The following features are **explicitly deferred** to post-MVP:

- User accounts and authentication
- Scan history and saved products
- Personalised allergen filtering
- Multi-language product name display
- Regional or localised scoring variants
- Native mobile application (iOS / Android)
- LLM-powered ingredient explanations
- Contributing data corrections to Open Food Facts
- Nutri-Score or NOVA Group integration
- Offline mode

---

## 6. Product Principles

| Principle | Rule |
|---|---|
| **Data honesty** | Missing nutrition values are shown as missing, never as zero or estimated |
| **Transparency** | The scoring methodology is public and explained in the UI |
| **No AI invention** | AI features (if added later) may explain or summarise — never generate nutrition numbers |
| **Data provenance** | Every data point has a traceable source |
| **Allergen safety** | Allergen data is crowd-sourced; a legal disclaimer is mandatory |

---

## 7. Business and Legal Constraints

- Product data sourced from Open Food Facts (ODbL 1.0 licence). Attribution is mandatory.
- Allergen data must carry a disclaimer: not a substitute for label reading or medical advice.
- No monetisation model is defined yet. Architecture must not preclude future monetisation.
- Developer: solo. No team. No dedicated operations.

---

## 8. Success Criteria for MVP

- A user can scan or enter any EAN-13 / UPC-A barcode and reach a product page within a reasonable time.
- The product page shows nutrition facts, ingredients, allergens, and a nutrition score (or an honest "cannot score" state).
- Missing data is surfaced clearly — never hidden.
- The application is usable on a mobile browser.
- The scoring methodology is documented publicly.
