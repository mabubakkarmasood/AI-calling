import { Link } from 'react-router-dom';
import { Ticket } from 'lucide-react';
import { CouponCodesTab } from './AdminPromos';

export default function AdminCouponCodes() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Ticket className="w-7 h-7 text-amber-600 shrink-0" />
          Coupon codes
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Codes customers enter on the checkout order summary. Package card promos are under{' '}
          <Link to="/admin/promos" className="text-amber-700 dark:text-amber-400 font-medium hover:underline">
            Promotions
          </Link>
          .
        </p>
      </div>
      <CouponCodesTab />
    </div>
  );
}
