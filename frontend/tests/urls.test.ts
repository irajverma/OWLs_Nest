import test from "node:test";
import assert from "node:assert/strict";

import { isSafeHttpUrl } from "../lib/urls";

test("isSafeHttpUrl accepts valid http and https image URLs", () => {
  assert.equal(
    isSafeHttpUrl("https://images.openfoodfacts.org/images/products/front.jpg"),
    true
  );
  assert.equal(isSafeHttpUrl("http://localhost:8000/static/product.png"), true);
  assert.equal(
    isSafeHttpUrl("  https://images.openfoodfacts.org/padded.jpg  "),
    true
  );
});

test("isSafeHttpUrl rejects unsafe schemes, relative paths, blanks, and malformed URLs", () => {
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:image/png;base64,AAAA"), false);
  assert.equal(isSafeHttpUrl("ftp://images.openfoodfacts.org/front.jpg"), false);
  assert.equal(isSafeHttpUrl("/relative/path.jpg"), false);
  assert.equal(isSafeHttpUrl("not a url"), false);
  assert.equal(isSafeHttpUrl(""), false);
  assert.equal(isSafeHttpUrl("   "), false);
  assert.equal(isSafeHttpUrl(null), false);
});
