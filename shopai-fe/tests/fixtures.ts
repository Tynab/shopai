import type { Product } from "@/lib/types";

export function makeProduct(overrides: Partial<Product> = {}): Product {
  return {
    id: "p001",
    name: "Tai nghe Bluetooth AirBeat S3",
    slug: "tai-nghe-bluetooth-airbeat-s3",
    description: "Tai nghe không dây",
    price: 459000,
    original_price: 699000,
    category: "Điện tử",
    rating: 4.8,
    sold_count: 2380,
    stock: 3,
    image_url: "https://example.com/a.jpg",
    variants: ["Đen", "Trắng"],
    tags: ["tai nghe"],
    ...overrides
  };
}

export function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
