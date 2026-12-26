/** The dish that stands for each part of the menu. */
export const SECTION_DISH: Record<string, string> = {
  burgers: 'Crispy Chicken Burger', pizza: 'Margherita Pizza', chinese: 'Veg Hakka Noodles', biryani: 'Hyderabadi Chicken Biryani', 'north-indian': 'Paneer Butter Masala', 'south-indian': 'Masala Dosa', 'street-food': 'Pani Puri',
  healthy: 'Quinoa Salad', seafood: 'Prawn Curry', beverages: 'Fresh Lime Soda', desserts: 'Gulab Jamun', combos: 'Classic Chicken Burger',
}
const MEATLESS: Record<string, string> = { burgers: 'Veggie Burger', biryani: 'Veg Dum Biryani', combos: 'Veggie Burger' }
/** What a category looks like to this customer: no meat on the picture for someone who doesn't eat it. */
export const sectionDish = (key: string, diet: string) => (diet !== 'nonveg' && MEATLESS[key]) || SECTION_DISH[key]
