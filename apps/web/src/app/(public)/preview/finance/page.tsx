import PreviewFrame from "../_components/preview-frame";
import FinancePreview from "@/features/preview/finance-preview";

export const metadata = { title: "生活记账预览" };

export default function PublicFinancePreview() { return <PreviewFrame current="finance"><FinancePreview /></PreviewFrame>; }
