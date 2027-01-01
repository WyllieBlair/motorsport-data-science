// What each piece of the car in the garage does on a real car, and what this model does with it. Sizes come from the FIA's 2022 technical regulations.
const RULES = ['FIA, 2022 technical regulations', 'https://www.fia.com/sites/default/files/2022_formula_1_technical_regulations_-_iss_4_-_2021-04-30.pdf'];
const F1 = 'https://www.formula1.com/en/latest/article/';

export const PARTS = [
  {
    id: 'front-wing', name: 'Front wing',
    does: 'It presses the front tyres on to the road and sets up the air for the rest of the car. The 2022 rules allow it up to four elements, one behind the other.',
    here: 'The front wing angle slider tilts the three flaps and the height slider moves the whole wing. The page works out the air again each time, for a flat slice of a simple wing with one element.',
    source: RULES,
  },
  {
    id: 'nose', name: 'Nose',
    does: 'It soaks up energy in a crash from the front. The 2022 cars got a longer nose for that reason.',
    here: 'The model leaves it out. In the drawing its tip follows the front wing when you change the height.',
    source: ['Formula 1, 10 things you need to know about the 2022 car', `${F1}10-things-you-need-to-know-about-the-all-new-2022-f1-car.4OLg8DrXyzHzdoGrbqp6ye`],
  },
  {
    id: 'chassis', name: 'Chassis',
    does: 'This is the main body, with the driver inside, and everything else is attached to it.',
    here: 'The model treats the whole car as one weight, with a fixed share on each axle. The fuel slider adds to that weight.',
    source: ['Formula 1, glossary', `${F1}f1-glossary-a-e.1MFONigMlQSbSQtpP7YCy2`],
  },
  {
    id: 'halo', name: 'Halo',
    does: 'This titanium frame protects the driver’s head from debris and other cars. Every team uses the same basic part.',
    here: 'The model leaves it out, and no slider changes it.',
    source: ['Mercedes, introducing the halo', 'https://www.mercedesamgf1.com/news/insight-introducing-the-halo'],
  },
  {
    id: 'sidepods', name: 'Sidepods',
    does: 'They hold the radiators that cool the engine and its electric parts, and their shape guides air towards the back of the car.',
    here: 'The model leaves out cooling. Their effect on the air is part of the car’s fixed downforce and drag, so no slider changes it.',
    source: ['Formula 1, glossary', `${F1}f1-glossary-p-t.GBhLQtpeu9b8LrK5VM0F1`],
  },
  {
    id: 'engine-cover', name: 'Engine cover',
    does: 'It wraps the engine. The opening above the driver’s head feeds the engine with air.',
    here: 'The model has one fixed engine power, fitted to a real lap. The engine isn’t drawn, because no measured shape of one is public.',
    source: ['Formula 1, glossary', `${F1}f1-glossary-a-e.1MFONigMlQSbSQtpP7YCy2`],
  },
  {
    id: 'floor', name: 'Floor',
    does: 'Air speeding up underneath it sucks the car down. It makes most of the downforce.',
    here: 'Its downforce is part of a fixed total, fitted to a real lap. It has no slider, because no open data shows how it changes with ride height.',
    source: ['Mercedes, downforce in Formula One, explained', 'https://www.mercedesamgf1.com/news/feature-downforce-in-formula-one-explained'],
  },
  {
    id: 'rear-wing', name: 'Rear wing',
    does: 'It presses the rear tyres on to the road and adds drag. The 2022 rules ask for exactly two elements, and the rear one is the flap.',
    here: 'The rear wing angle slider changes downforce and drag by textbook wing theory. The model never lets the wing stall, which a real one would.',
    source: RULES,
  },
  {
    id: 'flap', name: 'Rear wing flap',
    does: 'Until 2025 the driver could open it on set straights to cut drag. The 2022 rules let the gap in front of it grow from 10 mm to 85 mm.',
    here: 'In qualifying it opens on the two straights where real cars opened it, and the drag falls. In the race it stays shut.',
    source: RULES,
  },
  {
    id: 'suspension', name: 'Suspension',
    does: 'It lets the wheels move over bumps, so that all four tyres keep their grip on the road.',
    here: 'The model leaves it out. The car in the model never leans or bounces, though weight does shift between the axles as it brakes and speeds up.',
    source: ['Formula 1, pull-rod and push-rod suspension', `${F1}explainer-whats-the-difference-between-pull-rod-and-push-rod-suspension.1I3wL4LEL0nQZbKZbx1Dhz`],
  },
  {
    id: 'brakes', name: 'Brakes',
    does: 'Each wheel has a carbon disc. The front discs are larger than the rear ones, and the driver can move braking between the front and the rear.',
    here: 'The brakes slider sets the share of the braking done at the front. Braking stops growing when either end runs out of grip. Heat and wear are left out.',
    source: ['Brembo, Formula 1', 'https://www.brembo.com/en/motorsport/formula1'],
  },
  {
    id: 'wheels', name: 'Wheels and tyres',
    does: 'Every force on the car reaches the road through the tyres. Softer tyres grip more and wear out sooner. The colour on the side shows which one is fitted.',
    here: 'The tyre choice changes grip, and in the race how fast that grip fades. Both were measured from real races at Interlagos. Tyre temperature is left out.',
    source: ['Formula 1, beginner’s guide to tyres', `${F1}the-beginners-guide-to-formula-1-tyres.61SvF0Kfg29UR2SPhakDqd`],
  },
];
