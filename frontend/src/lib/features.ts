// Parts of the app that are built but cannot show anything yet.
//
// eBay needs a developer key (stage 4 of the product spec). Until then every eBay screen,
// button and sales block is hidden, so nothing in the app leads to an empty page. To bring
// them back: add the key on the server, then set `ebay` to true.
export const features = { ebay: false };
