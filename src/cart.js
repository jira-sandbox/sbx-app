// A tiny shopping cart used only to exercise the review checks.
// Break a test on purpose (for example, change the tax rate) to see a failed check.

export const TAX_RATE = 0.1;
//update-check test
export function createCart() {
  return { items: [] };
}

export function addItem(cart, name, price, quantity = 1) {
  if (!name) throw new Error("Item name is required");
  if (price < 0 || quantity < 1) throw new Error("Price and quantity must be positive");
  return { items: [...cart.items, { name, price, quantity }] };
}

export function subtotal(cart) {
  return cart.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
}

export function total(cart) {
  return Math.round(subtotal(cart) * (1 + TAX_RATE) * 100) / 100;
}
//test code flow 
