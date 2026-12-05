import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DA301 Đề 06 — Data Analytics Agent (Chuỗi Sắc Việt)",
  description:
    "Phân tích giảm giá và cơ cấu doanh thu thời trang — Đóng góp nhóm hàng và kênh bán vào thay đổi lợi nhuận gộp Q3 vs Q4/2025.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
