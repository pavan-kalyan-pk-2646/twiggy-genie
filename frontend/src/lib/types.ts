export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'
export type OrderStatus = 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED'

export interface Address { id: string; label: string; line1: string; area: string; city: string; pincode: string | null; is_default: boolean; latitude?: number | null; longitude?: number | null; precision: 'exact' | 'area' | 'city' }
export interface User {
  id: string; email: string; full_name: string; phone: string | null; city: string; default_budget: number | null
  diet: Diet; spice_preference: number | null; allergens: string[]; addresses: Address[]
}
export interface Dish {
  photos?: string[]
  dish_id: string; restaurant_id: string; restaurant_name: string; name: string; description: string; category: string; price: number
  diet_type: string | null; spice_level: number | null; rating: number | null; is_available: boolean; allergens: string[]
  allergen_info_available: boolean; eta_minutes: number; total_for_one: number; safe_for_you: boolean; blocked_reasons: string[]
  options?: OptionGroup[]; is_demo?: boolean
}
export interface Choice { code: string; name: string; price: number; allergens?: string[]; diet_type?: string | null }
export interface OptionGroup { code: string; name: string; type: 'one' | 'many'; choices: Choice[] }
export interface Picked { code: string; name: string; price: number }
export interface Related { goes_with: Dish[]; more_like_this: Dish[] }
export interface Browse { city: string; dishes: Dish[]; sections: { key: string; name: string; dishes: number }[]; similar?: Dish[] }
export interface HomeData { sections: Browse['sections']; picks: { dish: Dish; reason: string }[]; best: { dish: Dish; sold: number }[]; combos: Dish[]; recent: Dish[]; popular: Dish[]; places: Restaurant[]; near: Restaurant[]; active_orders: Order[]; past_orders: Order[] }
export type Suggestion = { type: 'recent'; text: string } | { type: 'dish'; text: string; count: number } | { type: 'section'; text: string; key: string } | { type: 'restaurant'; text: string; restaurant_id: string }
export interface Restaurant {
  restaurant_id: string; name: string; description: string; description_flagged: boolean; cuisines: string[]; city: string; area: string
  rating: number | null; rating_count: number; price_for_two: number | null; price_band?: number | null; is_pure_veg: boolean; is_open: boolean
  opens_at: string | null; closes_at: string | null; distance_km: number; latitude?: number | null; longitude?: number | null; eta_minutes: number; data_source: string; matching_dishes: Dish[]
}
export interface Limits { diet: Diet; allergens: string[]; budget: number | null }
export interface SearchResult { count: number; city: string; restaurants: Restaurant[]; limits_applied: Limits }
export interface Menu { restaurant: Restaurant; dishes: Dish[]; hidden_for_safety: number; limits_applied: Limits }
export interface Totals { subtotal: number; packaging_fee: number; delivery_fee: number; tax: number; total: number }
export interface CartLine {
  photos?: string[]
  dish_id: string; name: string; category: string; diet_type: string | null; spice_level: number | null
  options?: Picked[]; unit_price: number; quantity: number; line_total: number; is_available: boolean
}
export interface Cart {
  cart_id: string; version: number; restaurant_id: string | null; restaurant_name: string | null; items: CartLine[]; item_count: number
  totals: Totals; eta_minutes: number; limits_applied: Limits; over_budget: boolean
}
export interface Preview {
  confirmation_id: string; expires_at: string; cart: Cart; deliver_to: string; payment: string
  needs_budget_approval: boolean; needs_high_value_approval: boolean; notices: string[]
}
export interface Point { latitude: number; longitude: number; precision: 'exact' | 'area' | 'city' }
export interface Order {
  order_id: string; code: string; confirmation_id?: string; status: OrderStatus; restaurant_id: string; restaurant_name: string; restaurant_area: string
  items: { photos?: string[]; dish_id: string | null; name: string; category: string; diet_type: string | null; options?: Picked[]; unit_price: number; quantity: number; line_total: number }[]
  totals: Totals; placed_at: string; eta_minutes: number; minutes_remaining: number; progress: number; rider_progress: number; estimated_delivery_at: string
  restaurant_at?: Point | null; destination_at?: Point | null
  distance_km: number; can_cancel: boolean; deliver_to: { label: string; line1: string; area: string; city: string }; payment: string; paid_online?: boolean
  events: { status: OrderStatus; note: string; occurred_at: string }[]; simulation_note: string
}
export interface TraceStep { id: string; name: string; args: Record<string, unknown>; ok?: boolean; phase?: boolean; summary?: string; error_code?: string | null; ms?: number }
export type Card =
  | { type: 'results'; data: SearchResult } | { type: 'menu'; data: Menu } | { type: 'preview'; data: Preview; order?: { order_id: string; code: string } | null } | { type: 'order'; data: Order } | { type: 'plan'; data: GroupPlan }
export interface ChatMessage { id: string; role: 'user' | 'assistant'; content: string; trace: TraceStep[]; cards: Card[]; streaming?: boolean; error?: string }
export interface GroupPlan {
  restaurant_id: string; restaurant_name: string; eta_minutes: number
  people: { label: string; diet: Diet; stated: boolean; allergens: string[]; dish_id: string; dish: string; price: number; diet_type: string | null; spice_level: number | null; why: string }[]
  items: { dish_id: string; name: string; price: number; quantity: number; diet_type?: string | null }[]
  totals: Totals; budget: number | null; left: number | null; avoided: string[]; left_out: number; kitchens_checked: number; notes: string[]
}
export interface Taste { spice: number | null; orders: number; cuisines: string[]; dishes: string[] }
export interface EvalSummary {
  graded: number; passed: number; task_success_rate: number; constraint_violation_rate: number; dietary_violations: number; allergen_violations: number; budget_violations: number; confirmation_violations: number
  average_tool_calls: number; average_turn_latency_ms: number; p95_turn_latency_ms: number; estimated_cost_usd: number | null
}
export interface EvalResult { id: string; scenario: string; passed: boolean; failures: string[]; tools: string[]; tool_calls: number; latency_ms: number[]; turns: string[]; replies: string[] }
export interface ToolLine { at: string; source: string; tool: string; ok: boolean; error_code: string | null; ms: number }
export interface Evaluation {
  agent: { provider: string; model: string | null; is_language_model: boolean; note: string }
  catalogue: { source: string | null; restaurants: number; dishes: number; closed: number; withheld_descriptions: number; dishes_without_allergen_data: number }
  tools: { name: string; description: string; read_only: boolean; destructive: boolean }[]
  activity: null | {
    api: { since: string; routes: { route: string; calls: number; client_errors: number; server_errors: number; average_ms: number; slowest_ms: number }[]; failures: { at: string; route: string; status: number }[] }
    totals: { customers: number; evaluator_accounts: number; orders: number; orders_by_status: Record<OrderStatus, number> }
    tools: { totals: { source: string; tool: string; runs: number; refused: number; average_ms: number }[]; recent: ToolLine[]; refused: ToolLine[] }
  }
  suites: Partial<Record<'official' | 'report', { meta: { generated_at: string; restaurants: number; dishes: number; source: string; intents_file: string }; summary: EvalSummary; results: EvalResult[] }>>
  history: ({ at: string; suite: string; agent: string } & EvalSummary)[]
}
