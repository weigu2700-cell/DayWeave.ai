import PreviewFrame from "../_components/preview-frame";
import FamilyPreview from "@/features/preview/family-preview";

export const metadata = { title: "家庭空间预览" };

export default function PublicFamilyPreview() { return <PreviewFrame current="family"><FamilyPreview /></PreviewFrame>; }
