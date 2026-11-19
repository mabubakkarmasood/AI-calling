import type { LegalPageMeta } from './legalTypes';

export const termsOfService: LegalPageMeta = {
  title: 'Terms of Service',
  eyebrow: 'Legal',
  description:
    'The agreement between you and Advancall governing access to our website, platform, and AI communication services.',
  lastUpdated: 'March 15, 2026',
  sections: [
    {
      id: 'acceptance',
      title: '1. Acceptance of terms',
      paragraphs: [
        'These Terms of Service ("Terms") govern your access to and use of the Advancall website, applications, APIs, and related services (collectively, the "Services") operated by Advancall ("Advancall," "we," "us," or "our").',
        'By creating an account, clicking "I agree," or using the Services, you agree to these Terms and our Privacy Policy. If you use the Services on behalf of an organization, you represent that you have authority to bind that organization.',
        'If you do not agree, do not access or use the Services.',
      ],
    },
    {
      id: 'services',
      title: '2. Description of services',
      paragraphs: [
        'Advancall provides software for AI-assisted voice calling, messaging, campaigns, lead management, integrations, and related analytics. Features vary by subscription plan.',
        'We may modify, suspend, or discontinue features with reasonable notice when practicable. Beta or preview features may be offered as-is without warranties.',
      ],
    },
    {
      id: 'accounts',
      title: '3. Accounts and security',
      paragraphs: [
        'You must provide accurate registration information and keep credentials confidential. You are responsible for all activity under your account.',
        'Notify us promptly of unauthorized access. We may suspend or terminate accounts that violate these Terms or pose security risk.',
      ],
    },
    {
      id: 'subscriptions',
      title: '4. Subscriptions, billing, and usage',
      paragraphs: [
        'Paid plans are billed according to the pricing shown at checkout or in your order form. Usage-based limits (calls, messages, tokens, seats) apply as described in your plan and in-product documentation.',
        'Fees are non-refundable except where required by law or expressly stated in a separate agreement. We may change prices for renewal terms with advance notice.',
        'Failure to pay may result in suspension or downgrade of the Services.',
      ],
    },
    {
      id: 'acceptable-use',
      title: '5. Acceptable use',
      paragraphs: [
        'You agree to use the Services lawfully and in compliance with telecommunications, privacy, marketing, and anti-spam rules applicable to you and your contacts.',
      ],
      bullets: [
        'Obtain all required consents before placing automated or AI-assisted calls, sending messages, or recording conversations.',
        'Do not use the Services for harassment, fraud, illegal robocalling, impersonation, or transmission of malware.',
        'Do not attempt to reverse engineer, scrape, or overload the platform except through documented APIs within rate limits.',
        'Do not upload content that infringes intellectual property or violates third-party rights.',
        'Comply with carrier, Twilio, Meta/WhatsApp, and other provider policies when using integrated channels.',
      ],
    },
    {
      id: 'customer-content',
      title: '6. Your content and data',
      paragraphs: [
        'You retain ownership of content you submit ("Customer Content"). You grant Advancall a worldwide, non-exclusive license to host, process, transmit, and display Customer Content solely to provide and improve the Services, including training or tuning models only where you have opted in or as permitted by your agreement.',
        'You are solely responsible for Customer Content and for obtaining rights and consents needed to use it with the Services.',
      ],
    },
    {
      id: 'intellectual-property',
      title: '7. Intellectual property',
      paragraphs: [
        'Advancall and its licensors own the Services, software, branding, and documentation. Except for the limited rights expressly granted, no license is implied.',
        'Feedback you provide may be used by us without restriction or compensation.',
      ],
    },
    {
      id: 'third-party',
      title: '8. Third-party services',
      paragraphs: [
        'Integrations and third-party tools are subject to their own terms. We are not responsible for third-party services. Your use of Google, CRM, payment, or telephony providers is at your own risk and under their policies.',
      ],
    },
    {
      id: 'disclaimers',
      title: '9. Disclaimers',
      paragraphs: [
        'THE SERVICES ARE PROVIDED "AS IS" AND "AS AVAILABLE." TO THE MAXIMUM EXTENT PERMITTED BY LAW, ADVANCALL DISCLAIMS ALL WARRANTIES, EXPRESS OR IMPLIED, INCLUDING MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NON-INFRINGEMENT.',
        'AI-generated voice and text may contain errors. You are responsible for reviewing outputs and for decisions made based on the Services.',
      ],
    },
    {
      id: 'limitation',
      title: '10. Limitation of liability',
      paragraphs: [
        'TO THE MAXIMUM EXTENT PERMITTED BY LAW, ADVANCALL AND ITS AFFILIATES, OFFICERS, EMPLOYEES, AND SUPPLIERS WILL NOT BE LIABLE FOR ANY INDIRECT, INCIDENTAL, SPECIAL, CONSEQUENTIAL, OR PUNITIVE DAMAGES, OR ANY LOSS OF PROFITS, REVENUE, DATA, OR GOODWILL.',
        'OUR TOTAL LIABILITY FOR ANY CLAIM ARISING OUT OF THESE TERMS OR THE SERVICES WILL NOT EXCEED THE AMOUNTS YOU PAID TO ADVANCALL IN THE TWELVE (12) MONTHS BEFORE THE EVENT GIVING RISE TO THE CLAIM, OR ONE HUNDRED U.S. DOLLARS ($100) IF YOU HAVE NOT PAID FEES.',
        'Some jurisdictions do not allow certain limitations; in those cases, our liability is limited to the fullest extent permitted by law.',
      ],
    },
    {
      id: 'indemnity',
      title: '11. Indemnification',
      paragraphs: [
        'You will defend, indemnify, and hold harmless Advancall from claims, damages, and expenses (including reasonable attorneys’ fees) arising from your Customer Content, your use of the Services in violation of law or these Terms, or your violation of third-party rights.',
      ],
    },
    {
      id: 'termination',
      title: '12. Termination',
      paragraphs: [
        'You may stop using the Services at any time. We may suspend or terminate access for breach of these Terms, non-payment, or to protect the platform.',
        'Upon termination, your right to use the Services ends. Provisions that by nature should survive (fees owed, disclaimers, limitation of liability, indemnity, governing law) will survive.',
      ],
    },
    {
      id: 'governing-law',
      title: '13. Governing law and disputes',
      paragraphs: [
        'These Terms are governed by the laws of the State of Delaware, United States, without regard to conflict-of-law rules, except where mandatory consumer protections apply in your jurisdiction.',
        'Disputes will be resolved in the state or federal courts located in Delaware, unless we agree to alternative dispute resolution in writing.',
      ],
    },
    {
      id: 'general',
      title: '14. General',
      paragraphs: [
        'These Terms constitute the entire agreement regarding the Services and supersede prior understandings on the same subject. If any provision is unenforceable, the remainder stays in effect.',
        'We may assign these Terms; you may not assign without our consent. Notices may be sent to the email on your account or posted in the product.',
      ],
    },
    {
      id: 'contact',
      title: '15. Contact',
      paragraphs: [
        'Questions about these Terms: hello@advancall.com or /contact on our website.',
      ],
    },
  ],
};
