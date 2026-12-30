"use server";

import { executeCompareSlotLookup } from "../../lib/compare";
import type { ProductRouteViewModel } from "../../lib/product-view";

/**
 * Loads a single product comparison slot on the server using live
 * `cache: "no-store"` semantics and `INTERNAL_API_URL` resolution, enforcing
 * string typing and GS1 validation while sanitizing internal error details.
 */
export async function loadCompareSlotAction(
  rawBarcode: unknown
): Promise<ProductRouteViewModel> {
  return executeCompareSlotLookup(rawBarcode);
}
