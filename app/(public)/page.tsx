import { brand, pageMetadata, publicPages, publicUrl } from "@/app/_seo/site";
import ProductHome from "@/presentation/public/product-home";

export const metadata = pageMetadata("/");

export default function Home() {
  const schema = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebSite",
        "@id": publicUrl("/#website"),
        name: brand,
        alternateName: "DayWeave",
        url: publicUrl("/"),
        inLanguage: "zh-CN",
      },
      {
        "@type": "WebApplication",
        name: brand,
        url: publicUrl("/"),
        inLanguage: "zh-CN",
        applicationCategory: "ProductivityApplication",
        operatingSystem: "Web",
        description: publicPages["/"].description,
        featureList: ["待办任务管理", "手动排程", "日视图与周视图", "日历事件管理"],
      },
    ],
  };
  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schema).replace(/</g, "\\u003c") }}
      />
      <ProductHome />
    </>
  );
}
