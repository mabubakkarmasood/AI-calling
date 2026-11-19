import WebsiteLayout from '../WebsiteLayout';
import LegalPageContent from './LegalPageContent';
import { privacyPolicy } from '../data/privacyContent';

export default function WebsitePrivacy() {
  return (
    <WebsiteLayout>
      <LegalPageContent meta={privacyPolicy} />
    </WebsiteLayout>
  );
}
