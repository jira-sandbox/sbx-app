import { test } from "node:test";
import assert from "node:assert/strict";
import { createCart, addItem, subtotal, total } from "../src/cart.js";

test("an empty cart totals zero", () => {
  assert.equal(total(createCart()), 0);
});

test("subtotal multiplies price by quantity", () => {
  const cart = addItem(addItem(createCart(), "Tea", 3, 2), "Cake", 4);
  assert.equal(subtotal(cart), 10);
});

test("total adds 10% tax", () => {
  const cart = addItem(createCart(), "Book", 20);
  assert.equal(total(cart), 22);
});

test("an item needs a name", () => {
  assert.throws(() => addItem(createCart(), "", 5));
});
