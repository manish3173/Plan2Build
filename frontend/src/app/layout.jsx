import "./globals.css";

export const metadata = {
  title: "Plan2Build — Floor plan to 3D building",
  description:
    "Turn architectural floor plans into interactive, measurable 3D building models.",
  icons: {
    icon: "/plan2build-mark.png",
    apple: "/plan2build-mark.png",
  },
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
