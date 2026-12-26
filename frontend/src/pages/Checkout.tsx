import { useEffect } from 'react'
import { Navigate } from 'react-router-dom'
import { useReview } from '../lib/review'

/** Old links to /checkout still work: they open the confirmation screen over the cart. */
export default function Checkout() {
  const show = useReview((s) => s.show)
  useEffect(() => { void show() }, [show])
  return <Navigate to="/cart" replace />
}
