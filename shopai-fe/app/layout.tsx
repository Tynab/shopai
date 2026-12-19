import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ShopAI Assistant",
  description: "Demo sàn thương mại điện tử có trợ lý AI chăm sóc khách hàng: tư vấn sản phẩm, tra đơn và chính sách."
};

export const viewport: Viewport = {
  themeColor: "#ee4d2d"
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
