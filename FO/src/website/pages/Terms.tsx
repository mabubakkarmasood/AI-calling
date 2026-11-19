import WebsiteLayout from '../WebsiteLayout';
import LegalPageContent from './LegalPageContent';
import { termsOfService } from '../data/termsContent';

export default function WebsiteTerms() {
  return (
    <WebsiteLayout>
      <LegalPageContent meta={termsOfService} />
    </WebsiteLayout>
  );
}
