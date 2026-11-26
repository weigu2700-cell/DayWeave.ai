import { brand, pageMetadata, publicPages, publicUrl } from "@/app/_seo/site";
import ProductGuide from "@/presentation/public/product-guide";

export const metadata = pageMetadata("/guide");

export default function GuidePage() {
  const schema = {
    "@context": "https://schema.org",
    "@type": "WebPage",
    name: publicPages["/guide"].title,
    description: publicPages["/guide"].description,
    inLanguage: "zh-CN",
    url: publicUrl("/guide"),
    isPartOf: { "@type": "WebSite", name: brand, url: publicUrl("/") },
  };
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schema).replace(/</g, "\\u003c") }}
      />
      <ProductGuide />
    </>
  );
}
