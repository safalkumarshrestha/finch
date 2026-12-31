"""Modern looks: the person's words and photos stay as they are, bad looks are caught, and choices are learned from. The AIs are pretended here."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

from finch.websites import builder
from finch.websites import looks as l
from finch.assistant import Stop

DETAILS = """[Welcome]
Lake & Hills
Quiet places
lake.jpg
[Places]
Phewa | A calm lake | https://example.com/phewa | lake.jpg
Sarangkot | A hill <with> a view
[Good for]
Boats
Walks
[Contact]
hello@example.com
[Photo credits]
Lake | Asha Rai | CC0 | https://example.com/photo
[Look]
fresh
"""
CSS = l.OWN


class Site(unittest.TestCase):
    """A site in a folder of its own, with one bright photo."""

    def setUp(self):
        keep = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(keep.cleanup)
        for change in (patch.object(builder, 'SITES', Path(keep.name)), patch.object(l, 'LEARNED', Path(keep.name) / 'looks.json')):
            change.start()
            self.addCleanup(change.stop)
        self.folder = Path(keep.name) / 'lakes'
        self.folder.mkdir()
        (self.folder / 'details.txt').write_text(DETAILS, encoding='utf-8')
        Image.new('RGB', (300, 200), '#e8eef5').save(self.folder / 'lake.jpg')
        self.parts, self.look = l.details('lakes')
        self.html = l.words(self.parts)


class Words(Site):
    def test_every_text_is_there_and_nothing_is_invented(self):
        shown = builder.shown(self.html)
        for text in ('Lake & Hills', 'Quiet places', 'Phewa', 'A calm lake', 'A hill <with> a view', 'Boats', 'hello@example.com'):
            self.assertIn(text, ' '.join(shown))
        self.assertIn('<a class="button" href="https://example.com/phewa" aria-label="example.com, Phewa">example.com</a>', self.html)
        self.assertEqual(self.html.count('<img src="lake.jpg"'), 2)
        self.assertNotIn('lake.jpg', ' '.join(shown))
        self.assertIn('<footer>', self.html)
        self.assertIn('<a href="https://example.com/photo">Lake, Asha Rai, CC0</a>', self.html)
        self.assertNotIn('Photo credits', self.html)

    def test_photos_without_words_are_shown_as_photos(self):
        """Not as the names of their files, which is what happened on random websites."""
        html = l.words({'Welcome': [['Farm']], 'Gallery': [['a.jpg'], ['b.jpg'], ['c.jpg']], 'Story': [['We began in 2019.'], ['a.jpg'], ['Come and see.']]})
        self.assertNotRegex(html, r'>[^<]*\.jpg')
        self.assertEqual([html.count('<article class="card"><img'), html.count('<div class="cards">'), html.count('<img')], [4, 2, 4])
        self.assertLess(html.index('We began'), html.rindex('<img'))
        self.assertLess(html.rindex('<img'), html.index('Come and see'))

    def test_a_link_without_a_name_shows_its_site(self):
        html = l.words({'Welcome': [['Farm']], 'More': [['https://www.example.com/a/long/address?x=1'], ['Come and see us in the green valley.']]})
        self.assertIn('href="https://www.example.com/a/long/address?x=1">example.com</a>', html)

    def test_a_link_can_have_words_of_its_own(self):
        html = l.words({'Welcome': [['Shop'], ['Order now https://example.com/order']], 'Shoes': [['Yeti', 'Rs. 5,249', 'See the shoe https://example.com/860']]})
        self.assertIn('href="https://example.com/order" aria-label="Order now, Shop">Order now</a>', html)
        self.assertIn('href="https://example.com/860" aria-label="See the shoe, Yeti">See the shoe</a>', html)
        self.assertNotIn('https', ' '.join(builder.shown(html)))

    def test_no_english_words_on_a_page_in_another_language(self):
        html = l.words({'स्वागत': [['आमाको भान्सा']], 'कक्षाहरू': [['मोमो', 'https://www.example.com/momo'], ['दाल भात', '९८००००००११']]})
        self.assertNotIn('More about', html)
        self.assertIn('>example.com</a>', html)
        self.assertIn('href="tel:9800000011">९८००००००११</a>', html)

    def test_a_phone_number_can_be_tapped(self):
        html = l.words({'Welcome': [['Shop']], 'Shops': [['New Road', '9800000011'], ['Support', '+977-9800000012']]})
        self.assertIn('<a class="button" href="tel:9800000011">9800000011</a>', html)
        self.assertIn('<a class="button" href="tel:+9779800000012">+977-9800000012</a>', html)

    def test_every_way_to_reach_someone_can_be_tapped(self):
        """The ways in which ten real places in Nepal write them. Four of ten pages were of little use without this."""
        html = l.words({'Welcome': [['CIWEC'], ['Kathmandu: +977-1-4000001 (24/7)']], 'Contact': [['9800000015, 9800000014'], ['Hotel: (+977) 1 400 0005, 400 0006'], ['WhatsApp +977 9800 000 013'],
                        ['Coffee to your door: example.com'], ['www.example.org'], ['We tell the long story of our house on example.net/story and answer all letters to a@example.net.']]})
        for link in ('<a class="button" href="tel:+97714000001">Kathmandu: +977-1-4000001 (24/7)</a>', '<a class="button" href="tel:9800000015">9800000015</a>', '<a class="button" href="tel:9800000014">9800000014</a>',
                     '<p>Hotel: <a href="tel:+97714000005">(+977) 1 400 0005</a>, 400 0006</p>', 'href="https://wa.me/9779800000013"', '>Coffee to your door</a>', '>example.org</a>',
                     'house on <a href="https://example.net/story">example.net/story</a> and answer all letters to <a href="mailto:a@example.net">a@example.net</a>.</p>'):
            self.assertIn(link, html)

    def test_the_name_of_a_button_does_not_stop_in_the_middle(self):
        html = l.words({'Welcome': [['Treks']], 'Book': [['See all trips at www.example.com'], ['Shop now www.example.com'], ['Phone: 977-11-400001, 977-9800000016']]})
        self.assertIn('>See all trips at www.example.com</a>', html)
        self.assertIn('>Shop now</a>', html)
        self.assertIn('<p>Phone: <a href="tel:+97711400001">977-11-400001</a>, <a href="tel:+9779800000016">977-9800000016</a></p>', html)

    def test_a_long_sentence_among_cards_is_no_heading(self):
        note = 'The library is closed on New Year, Dashain, Tihar and on every other public holiday.'
        html = l.words({'Welcome': [['Library']], 'Hours': [['Winter', '8 to 5'], ['Summer', '8 to 6'], [note]]})
        self.assertIn(f'<p>{note}</p>', html)
        self.assertEqual(html.count('<h3>'), 2)

    def test_prices_stand_out(self):
        html = l.words({'Welcome': [['Shop']], 'Shoes': [['Yeti', 'Two colours', 'Rs. 5,249'], ['Mug', 'From 12 euros'], ['मोमो', 'रु १,२००'], ['Hours', '9 to 17']]})
        for price in ('Rs. 5,249', 'From 12 euros', 'रु १,२००'):
            self.assertIn(f'<p class="price">{price}</p>', html)
        self.assertEqual(html.count('class="price"'), 3)

    def test_only_photos_from_the_sites_folder_are_put_in(self):
        text = l.page(self.html, 'h1 {font-family: "Anek Latin"}', 'x', self.folder)
        self.assertEqual((text.count('data:image/jpeg'), text.count('@font-face')), (2, 1))
        self.assertFalse(l.PHOTO.fullmatch('../secret.jpg') or l.PHOTO.fullmatch('C:\\x.jpg'))
        with self.assertRaisesRegex(Stop, 'not in'):
            l.page('<img src="gone.jpg" alt="">', '', 'x', self.folder)

    def test_heights_of_the_screen_become_pixels_but_photos_are_left_alone(self):
        still = l._still('min-height: 50vh; top: 10.5svh; src: base64,AA/5vh+== </style>')
        self.assertIn('min-height: 400px; top: 84px; src: base64,AA/5vh+==', still)


class Learning(Site):
    def test_what_the_person_picks_is_tried_first_next_time(self):
        order = ['night', 'bento', 'swipe']
        (self.folder / 'looks').mkdir()
        for style in order:
            Image.new('RGB', (10, 10)).save(self.folder / 'looks' / f'{style}.png')
            (self.folder / 'looks' / f'{style}.html').write_text(style, encoding='utf-8')
        for style in ('swipe', 'bento', 'bento'):
            l.pick('lakes', style)
        self.assertEqual(l.promising(True)[0], 'bento')
        self.assertEqual(l.promising(True)[-1], 'night')

    def test_an_ai_has_the_first_idea_for_a_new_kind_of_site(self):
        """Six styles say little about a kind of site Finch has never seen, so an AI that costs no clicks is asked. The person's picks teach how far to trust it."""
        asked = []

        def write(prompt):
            asked.append(prompt)
            return '```css\n{ best: night; second: split }\n```', 1
        self.assertEqual((l.advice(self.parts, 'calm', write), asked), ([], []))          # where the person has to click, no extra question
        write.short = True
        ideas = l.advice(self.parts, 'calm', write)
        self.assertEqual((ideas, l.promising(True, ideas)[:2]), (['night', 'split'], ['night', 'split']))
        for part in ('Lake & Hills', 'Places: ', 'calm', 'night: '):
            self.assertIn(part, asked[0])
        self.assertNotIn('A calm lake', asked[0])                       # the names of the parts are enough
        for _ in range(4):                                              # the person keeps choosing something else than the AI's idea, on sites with other ideas
            l.learn('poster', 'night', True, ideas=['night'])
            l.learn('swipe', 'bento', True, ideas=['bento'])
        self.assertNotEqual(l.promising(True, ['gallery'])[0], 'gallery')

    def test_a_strange_answer_about_the_style_is_no_idea(self):
        def write(prompt):
            return '```css\nbody { margin: 0 }\n```', 1
        write.short = True
        self.assertEqual(l.advice(self.parts, '', write), [])

        def write(prompt):
            raise Stop('The AI page is down.')
        write.short = True
        self.assertEqual(l.advice(self.parts, '', write), [])

    def test_a_pick_teaches_about_the_ideas_of_that_time(self):
        def write(prompt):
            return ('```css\n{ best: night; second: split }\n```' if 'suit it best' in prompt else f'```css\n{CSS}\n```'), 1
        write.name, write.short = 'huggingface', True
        with patch.object(l, 'look_at', return_value=([], Image.new('RGB', (1670, 900)))):
            made = l.offer('lakes', None, write, lambda line: None)
        self.assertEqual([m['style'] for m in made][:2], ['night', 'split'])
        before = l.learned().worth
        l.pick('lakes', 'night by huggingface')
        self.assertGreater(l.learned().worth["the AI's first idea"], before.get("the AI's first idea", l.TRUST["the AI's first idea"]))


@unittest.skipUnless(builder.EDGE, 'needs Microsoft Edge')
class Looking(Site):
    def problems(self, css):
        return ' '.join(l.look_at(l.page(self.html, CSS + css, 'x', self.folder))[0])

    def test_one_card_missing_from_a_row_is_a_hole(self):
        self.assertIn('leave holes', self.problems('@media (min-width: 800px) { .cards .card.card:last-child {grid-column: span 2} }'))      # 5 of 6 columns

    def test_finchs_own_look_is_fine(self):
        self.assertEqual(self.problems(''), '')

    def test_text_that_cannot_be_read_on_a_photo(self):
        self.assertRegex(self.problems('header .words {background: none}'), r'hard to read: #ffffff on about #e[789a]e[def]f[4567] ')       # white words on a bright photo

    def test_the_colour_that_is_hard_to_read_on_is_the_one_that_is_named(self):
        half = [b'\x10\x10\x10'] * 7 + [b'\xe0\xe0\xe0'] * 3
        self.assertEqual(l._worst((255, 255, 255), half), b'\xe0\xe0\xe0')          # the light part, not the dark middle
        self.assertAlmostEqual(l._contrast((255, 255, 255), b'\x00\x00\x00'), 21)

    def test_the_ais_simple_rules_win_over_finchs_own(self):
        self.parts['Places'] = [[f'Lake {i}', 'Calm', 'lake.jpg'] for i in range(5)]
        self.html = l.words(self.parts)
        self.assertEqual(self.problems(''), '')
        self.assertIn('leave holes', self.problems('@media (min-width: 800px) { .card:nth-child(4) {grid-column: span 6} }'))

    def test_finchs_own_look_fits_any_number_of_cards(self):
        self.html = l.words({'Welcome': [['Lakes']], **{f'Part {n}': [[f'Lake {i}', 'Calm', 'lake.jpg'] for i in range(n)] for n in range(1, 8)}})
        self.assertEqual(self.problems(''), '')

    def test_the_layout_of_every_style_is_sound(self):
        """Finch puts everything in its place, so before an AI touches it nothing may be wrong: any number of cards, with, without and with some photos."""
        colours = 'body { --page: #f2f9f7; --card: #dcefe8; --ink: #14332c; --strong: #a83217; --deep: #1a4d3a }'

        def cards(photos, n):
            return [[f'Lake {i}', 'A calm lake', 'https://example.com/a', *['lake.jpg'] * (photos > i % 2)] for i in range(n)]
        tags = {'Good for': [['Boats'], ['Long walks']]}
        pages = [l.words({'Welcome': [['Lake & Hills', 'Quiet places', 'lake.jpg']], **tags, **{f'Some {n}': cards(1, n) for n in (3, 4)}, **{f'All {n}': cards(2, n) for n in range(1, 8)}}),
                 l.words({'Welcome': [['Lake & Hills', 'Quiet places']], **tags, **{f'None {n}': cards(0, n) for n in (2, 3)}})]
        with ThreadPoolExecutor(3) as pool:
            cases = [(s, p) for p in (0, 1) for s in l.STYLES]
            for case, (wrong, _) in zip(cases, pool.map(lambda c: l.look_at(l.page(pages[c[1]], l._start(c[0], pages[c[1]]) + colours, 'x', self.folder)), cases)):
                with self.subTest(case):
                    self.assertEqual(wrong, [])
        self.assertIn('.card:nth-child(1):nth-last-child(5) { grid-column: span 4; grid-row: span 2 }', l._start('bento', pages[0]))

    def test_long_words_and_a_link_at_the_top_fit_every_layout(self):
        """Found on kinds of pages that nothing was tuned on."""
        parts = {'Welcome': [['Internationalisation Office', 'Quiet places', 'hello@example.com', 'lake.jpg']], 'Telecommunications': [['Einkommensteuererklärungen', 'A calm lake', 'lake.jpg']] * 2, 'Three': [['Einkommensteuererklärungen', 'A calm lake', 'lake.jpg']] * 3}
        cases = [(style, l.words({n: [[p for p in line if photos or p != 'lake.jpg'] for line in lines] for n, lines in parts.items()})) for style in l.STYLES for photos in (True, False)]
        with ThreadPoolExecutor(3) as pool:
            for (style, html), (wrong, _) in zip(cases, pool.map(lambda c: l.look_at(l.page(c[1], l._start(*c), 'x', self.folder)), cases)):
                with self.subTest(style, photos='<img' in html):
                    self.assertEqual(wrong, [])

    def test_many_parts_and_a_bright_photo_fit_every_layout(self):
        """Many parts in the menu, a white photo behind white words, photos without words, and Nepali headings of two lines."""
        Image.new('RGB', (600, 400), 'white').save(self.folder / 'bright.jpg')
        parts = {'Welcome': [['बालबालिका तथा महिला स्वास्थ्य केन्द्र पोखरा', 'Quiet places', 'bright.jpg']], 'Gallery': [['bright.jpg'], ['lake.jpg'], ['lake.jpg']], 'One photo': [['lake.jpg']],
                 'Mixed': [['Lake', 'A calm lake', 'bright.jpg'], ['Hill', 'A green hill', 'https://example.com/a'], ['Town', 'An old town', 'lake.jpg']], **{f'Another part {i}': [['Some words.']] for i in range(6)}}
        html = l.words(parts)
        with ThreadPoolExecutor(3) as pool:
            for style, (wrong, _) in zip(l.STYLES, pool.map(lambda s: l.look_at(l.page(html, l._start(s, html), 'x', self.folder)), l.STYLES)):
                with self.subTest(style):
                    self.assertEqual(wrong, [])

    def test_many_short_things_share_the_rows_on_a_phone(self):
        shoes = [[name, 'Rs. 5,249', 'See the shoe https://example.com/860'] for name in ('Yeti', 'Axis', 'Venture', 'Aro', 'Atlas', 'AXL-115', 'Terrax', 'Koda', 'Nitro')]
        html = l.words({'Welcome': [['Shop']], 'Shoes': shoes, 'Classics': shoes[:4], 'Shops': [['New Road factory outlet', '9800000011']] * 4, 'Photos': [['Yeti', 'lake.jpg']] * 4})
        self.assertEqual(html.count('data-short'), 2)
        with ThreadPoolExecutor(3) as pool:
            for style, (wrong, picture) in zip(l.STYLES, pool.map(lambda s: l.look_at(l.page(html, l._start(s, html), 'x', self.folder)), l.STYLES)):
                with self.subTest(style):
                    self.assertEqual(wrong, [])
                    if style == 'poster':
                        self.assertLess(picture.height, l.look_at(l.page(html.replace(' data-short', ''), l._start(style, html), 'x', self.folder))[1].height - 900)         # six rows less

    def test_a_long_name_that_is_shortened_in_the_menu_is_fine(self):
        html = l.words({'Welcome': [['Computer Club of the Upper Valley Secondary School for Girls']], 'Gallery': [['Some words.']]})
        self.assertEqual(l.look_at(l.page(html, l._start('split', html), 'x', self.folder))[0], [])
        wrong = l.look_at(l.page(html, l._start('split', html) + '@media (max-width: 799px) { nav a:first-child { max-width: none; overflow: visible } nav { overflow: visible } }', 'x', self.folder))[0]
        self.assertIn('runs off the side', ' '.join(wrong))         # a name that really does

    def test_a_link_inside_a_sentence_is_fine(self):
        html = l.words({'Welcome': [['Hotel']], 'Contact': [['Hotel: (+977) 1 400 0005, 400 0006'], ['We tell the long story of our house on example.net/story and answer all letters to a@example.net.']]})
        self.assertEqual(l.look_at(l.page(html, l._start('bento', html), 'x', self.folder))[0], [])

    def test_very_wide_and_very_tall_photos_keep_a_normal_height(self):
        Image.new('RGB', (900, 225), '#5a7d9a').save(self.folder / 'pano.jpg')
        Image.new('RGB', (400, 900), '#5a7d9a').save(self.folder / 'tall.jpg')
        long = 'It took three years, two moves and a lot of patience, but in the end the whole house was rebuilt with the old stones and new windows.'
        for photo in ('pano.jpg', 'tall.jpg'):
            html = l.words({'Welcome': [['Farm']], 'People': [['One', 'Yes', 'lake.jpg'], ['Can I bring my dog to the garden?', 'No.', long, 'https://example.com', photo]] * 4})
            with self.subTest(photo):
                wrong, picture = l.look_at(l.page(html, l._start('bento', html), 'x', self.folder))
                self.assertEqual(wrong, [])
                self.assertLess(picture.height, 5600)

    def test_a_phone_number_stays_on_one_line(self):
        html = l.words({'Welcome': [['University']], 'Contact': [['Phone: 977-11-400001, 977-11-400002, 977-9800000016'], ['Write to a.long.name@example.com or look at example.com/a-long-address-of-a-page or at example.org/and-another-long-one']]})
        self.assertEqual(l.look_at(l.page(html, l._start('bento', html), 'x', self.folder))[0], [])

    def test_a_short_card_next_to_a_long_one_is_no_empty_box(self):
        long = 'It took three years, two moves and a lot of patience, but in the end the whole house was rebuilt with the old stones and new windows. ' * 3
        html = l.words({'Welcome': [['House']], 'Story': [['Short', 'No.'], ['Long', long], ['Short', 'No.']]})
        self.assertEqual(l.look_at(l.page(html, l._start('swipe', html), 'x', self.folder))[0], [])

    def test_buttons_next_to_each_other_do_not_touch(self):
        html = l.words({'Welcome': [['Shop'], ['Donate https://example.com/a'], ['Apply https://example.com/b']], 'Contact': [['a@example.com'], ['Book now https://example.com']]})
        wrong = l.look_at(l.page(html, l._start('bento', html) + '.button { margin: 0 !important }', 'x', self.folder))[0]
        self.assertIn('touches', ' '.join(wrong))
        self.assertEqual(l.look_at(l.page(html, l._start('bento', html), 'x', self.folder))[0], [])

    def test_no_big_empty_box_without_photos(self):
        """A tile over two rows is for a photo. With only a few words in it, it is an empty box."""
        html = l.words({'Welcome': [['Cafe']], 'Pizza': [['Margherita', 'NPR 950'], *[['Rompipalle', 'Tomato, mozzarella, spicy meat sauce, coriander and chillies', 'NPR 1,250']] * 4], 'Photos': [['Lake', 'lake.jpg']] * 5})
        wrong = l.look_at(l.page(html, l._start('bento', html) + '@media (min-width: 800px) { .card:nth-child(1):nth-last-child(5) { grid-row: span 2 !important } }', 'x', self.folder))[0]
        self.assertIn('empty box', ' '.join(wrong))
        self.assertEqual(l.look_at(l.page(html, l._start('bento', html), 'x', self.folder))[0], [])

    def test_the_first_button_can_be_seen(self):
        """The edge of the button has the colour of the words at the top, whatever the AI gives the other buttons."""
        html = l.words({'Welcome': [['ill', 'Open the online shop https://example.com']], 'Story': [['Some words.']]})
        picture = l.look_at(l.page(html, l._start('poster', html) + '.button { border: 1px solid #14213a; background: #f60; color: #111 }', 'x', self.folder))[1]
        top = picture.crop((0, 60, 1280, 700))
        lines = [bytes(top.crop((0, y, 1280, y + 1)).convert('L').tobytes()) for y in range(top.height)]
        self.assertTrue(any(b'\xff' * 120 in line and line[0] < 90 for line in lines))

    def test_photos_without_words_stay_a_normal_size(self):
        for n in (1, 2, 3):
            html = l.words({'Welcome': [['Farm']], 'Gallery': [['lake.jpg']] * n})
            for style in ('split', 'bento'):
                with self.subTest(style, n=n):
                    wrong, picture = l.look_at(l.page(html, l._start(style, html), 'x', self.folder))
                    self.assertEqual(wrong, [])
                    self.assertLess(picture.height, 2300)

    def test_lines_of_nepali_headings_do_not_touch(self):
        for text, close in (('सूची सूची सूची सूची सूची सूची', False), ('Lake and hill and town and lake', True)):
            html = l.words({'Welcome': [[text]]})
            self.assertEqual('h3 { line-height: 1.3 }' in l._start('poster', html), not close)

    def test_a_list_without_photos_lines_up_with_its_heading(self):
        html = l.words({'Shop': [['Bakery']], 'Every day': [['Hot bread', '90 rupees'], ['Hot cake', '80 rupees']]})
        _, picture = l.look_at(l.page(html, l._start('split', html) + 'h2 { color: #f00 } h3 { color: #00f }', 'x', self.folder))
        for start, end in ((0, 1270), (1290, 1670)):
            red, _, blue = picture.crop((start, 0, end, picture.height)).split()
            left = [c.point(lambda v: 255 * (v > 250)) for c in (ImageChops.subtract(red, blue), ImageChops.subtract(blue, red))]
            self.assertLess(abs(left[0].getbbox()[0] - left[1].getbbox()[0]), 6)

    def test_a_missing_answer_about_the_colours_does_no_harm(self):
        for style in ('bento', 'swipe'):
            with self.subTest(style):
                self.assertEqual(self.problems(l._start(style, self.html).removeprefix(CSS)), '')

    def test_a_photo_that_does_not_fill_its_card(self):
        self.assertIn('leaves an empty strip', self.problems('.card {min-height: 700px} .card img {position: absolute; inset: 0} .card .words {margin-top: auto}'))

    def test_a_few_colours_change_the_whole_page(self):
        """An AI that only answers the first small question still gives the page a look of its own."""
        wrong, picture = l.look_at(l.page(self.html, CSS + 'body { --page: #241a3d; --card: #33265a; --ink: #f4eefc; --strong: #ffc46b; --deep: #5a1230 }', 'x', self.folder))
        self.assertEqual(wrong, [])
        colours = {c for n, c in picture.crop((0, 0, 1280, picture.height)).getcolors(1 << 24) if n > 5000}
        for name, colour in dict(page=(36, 26, 61), card=(51, 38, 90), deep=(90, 18, 48)).items():
            self.assertIn(colour, colours, name)

    def test_a_row_to_swipe_shows_that_there_is_more(self):
        row = '.cards {display: flex; overflow-x: auto; gap: 0} .card {flex: 0 0 %s}'
        self.parts['Places'] = [[f'Lake {i}', 'Calm', 'lake.jpg'] for i in range(5)]
        self.html = l.words(self.parts)
        self.assertEqual(self.problems(row % 'min(78vw, 400px)'), '')
        self.assertIn('On a phone nothing shows that the cards of "Places" can be swiped', self.problems(row % '100%'))

    def test_lines_that_lie_on_top_of_each_other(self):
        self.assertIn('are too close together', self.problems('.card {line-height: 0}'))

    def test_a_page_without_credits_does_not_end_at_the_last_word(self):
        del self.parts['Photo credits']
        picture = l.look_at(l.page(l.words(self.parts), CSS, 'x', self.folder))[1].crop((0, 0, 1280, 9999))
        height = max(y for y in range(picture.height) if picture.getpixel((640, y)) != (136, 136, 136) and any(picture.getpixel((x, y)) != (243, 246, 251) for x in range(40, 500)) and picture.getpixel((640, y)) == (243, 246, 251))
        page = max(y for y in range(picture.height) if picture.getpixel((640, y)) == (243, 246, 251))
        self.assertGreater(page - height, 60)

    def test_a_menu_that_is_too_big(self):
        self.assertIn('the menu is', self.problems('nav {font-size: 60px}'))

    def test_a_word_broken_in_two(self):
        self.assertIn('the word "Sarangkot" is broken in two', self.problems('h3 {width: 90px}'))

    def test_what_is_hidden_or_in_the_way(self):
        says = self.problems('.lead {opacity: 0} h2 {width: 1500px} .card .words {position: absolute; top: 0} .card h3 {margin-bottom: -40px} footer {font-size: 9px}')
        says += self.problems('section {padding: 0} .cards {grid-template-columns: repeat(5, 1fr)} .cards .card.card {grid-column: span 1}')
        self.assertIn('On a computer the text "Places" (h2 in section) touches the edge', says)
        self.assertIn('leave holes', says)
        for problem in ('cannot be seen', 'sticks out', 'lies on top of', 'only 9px'):
            self.assertIn(problem, says)


@unittest.skipUnless(builder.EDGE, 'needs Microsoft Edge')
class Making(Site):
    def test_a_bad_look_is_repaired_once(self):
        asked = []

        def write(prompt):
            asked.append(prompt)
            return f'```css\n{CSS}{"h1 {opacity: 0}" if len(asked) == 1 else ""}\n```', 1
        made = l.make_look(self.parts, self.look, 'night', write, self.folder)
        self.assertEqual((made['wrong'], made['own'], len(asked)), ([], False, 2))
        self.assertIn('cannot be seen', asked[1])
        self.assertIn(l.STYLES['night'], asked[0])

    def test_an_ai_with_little_room_is_asked_in_steps_and_adds_repairs(self):
        class Small:
            name, short, asked, closed = 'small', True, [], 0

            def __call__(self, prompt):
                self.asked.append(prompt)
                css = {1: 'h1 { color: transparent } p { line-height: 1.5 } nav { font-weight: 600 }', 2: '', 3: '.card { margin: 0 0 40px }', 4: '@media (max-width: 800px) { h2 { color: #222 } h3 { col', 5: 'h1 { color: #fff }'}[len(self.asked)]
                return f'```css\n{css}\n```', 1

            def close(self):
                self.closed += 1
        write = Small()
        made = l.make_look(self.parts, self.look, 'night', write, self.folder)
        self.assertEqual((made['wrong'], made['own'], len(write.asked), write.closed), ([], False, 5, 1))
        self.assertIn(l.STYLES['night'], write.asked[0])
        for step, part in enumerate(('--deep: ;', '.lead', '.button:hover', 'footer a:hover')):
            self.assertEqual([part in a for a in write.asked[:4]], [i == step for i in range(4)], part)
        self.assertEqual([says in a for says, a in zip(l.PLACES['night'][:2], write.asked[1:])], [True] * 2)
        self.assertIn(l._start('night', self.html), made['page'])           # it changes Finch's own look, with everything in its place
        self.assertNotIn('A calm lake', ''.join(write.asked))               # short questions: only the shape of the page
        self.assertIn('cannot be seen', write.asked[4])
        self.assertIn('h2 { color: #222 } }', made['page'].replace('\n', ' '))        # what was cut off is closed properly

    def test_a_small_ai_cannot_move_things(self):
        css = l._design('.card { margin: 0 0 40px; font-size: 3px; line-height: 0; color: #222; border-radius: 9px } .cards { display: flex; gap: 9px } @media (min-width: 9px) { h1 { width: 90px; font-weight: 800 } }'
                        ' .button:hover { padding: 9px; background: var(--deep) } .tags li { padding: 4px 9px } nav { text-transform: uppercase; letter-spacing: 0 } body { --deep: #123456; min-height: 9px }')
        self.assertEqual(' '.join(css.split()), '.card { color: #222; border-radius: 9px } @media (min-width: 9px) { h1 { font-weight: 800 } } .button:hover { padding: 9px; background: var(--deep) } .tags li { padding: 4px 9px } '
                                                'nav { letter-spacing: 0 } body { --deep: #123456 }')

    def test_the_fade_behind_words_stays_finchs(self):
        """On random websites the AI's own fade also fell on cards without a photo, half light and half dark, where no colour can be read."""
        self.assertEqual(l._design('.card .words { background: linear-gradient(transparent, #123456); color: #ffffff } .words { background-color: #ffffff } .card { background: linear-gradient(to top, #123456 15%, transparent) }').strip(), '.card .words { color: #ffffff }')

    def test_a_button_with_a_colour_has_room_around_its_words(self):
        css = ' '.join(l._design('.button { background: red } .button:hover { background: blue } .button { background: none } .tags li { padding: 3px; background: red }').split())
        self.assertEqual(css, '.button { padding: 10px 18px; text-decoration: none; background: red } .button:hover { background: blue } .button { background: none } '
                              '.tags li { padding: 10px 18px; text-decoration: none; padding: 3px; background: red }')        # what the AI says itself comes last and wins

    def test_a_small_ai_that_skips_a_step_does_no_harm_and_one_that_skips_all_gets_no_credit(self):
        for answers, own in ((['h1 { color: #fff } .lead { color: #fff } nav { font-weight: 600 } body { line-height: 1.5 }', '', '', ''], False), ([''] * 8, True)):
            write = lambda prompt, left=list(answers): (f'```css\n{left.pop(0)}\n```', 1)
            write.short = True
            made = l.make_look(self.parts, self.look, 'night', write, self.folder)
            self.assertEqual((made['wrong'], made['own']), ([], own))

    def test_a_hopeless_ai_still_gives_a_good_page(self):
        made = l.make_look(self.parts, self.look, 'night', lambda prompt: ('Sorry, no.', 1), self.folder)
        self.assertTrue(made['own'])
        self.assertIn('Lake &amp; Hills', made['page'])

    def test_offer_and_pick(self):
        asked = []

        def write(prompt):
            asked.append(prompt)
            return f'```css\n{CSS}\n```', 1
        write.name = 'chatgpt'
        with patch.object(l, 'look_at', return_value=([], Image.new('RGB', (1670, 900)))):
            made = l.offer('lakes', ['night', 'poster'], write, lambda line: None)
        self.assertEqual([m['style'] for m in made], ['night', 'poster'])
        self.assertEqual([l.STYLES['night'] in asked[0], l.STYLES['poster'] in asked[1]], [True, True])      # one question at a time
        self.assertNotIn('https://', asked[0])                                                              # links only make the question longer
        self.assertFalse(l.LEARNED.exists())                                                                # only the person's pick teaches
        self.assertNotIn('A calm lake', asked[0])                                                           # only the shape of the page, so it fits in a link
        write.name = 'gemini'
        with patch.object(l, 'look_at', return_value=([], Image.new('RGB', (1670, 900)))):
            l.offer('lakes', ['poster'], write, lambda line: None)
        shown = l.side_by_side('lakes').read_text(encoding='utf-8')
        for look in ('Night by chatgpt', 'Poster by chatgpt', 'Poster by gemini', '3 looks', 'Copy pick', 'python -m finch.websites.looks pick'):
            self.assertIn(look, shown)
        file = l.pick('lakes', 'poster by gemini')
        self.assertEqual(file.read_bytes(), (self.folder / 'looks' / 'poster by gemini.html').read_bytes())
        self.assertEqual(l.promising(True)[0], 'poster')
        with self.assertRaisesRegex(Stop, 'no look called'):
            l.pick('lakes', 'other')

    def test_training_without_the_person(self):
        """Styles that come out clean win over those with problems, and those over looks that had to be thrown away. A page that is down says nothing."""
        def make(parts, look, style, write, folder):
            if style == 'split':
                raise Stop('The AI page is down.')
            return dict(style=style, page=style, picture=Image.new('RGB', (10, 10)), wrong=['x'] * (style == 'night'), own=style == 'poster', why=['The title is cut off.'])
        write, said = lambda prompt: None, []
        write.name, write.short = 'huggingface', True
        with patch.object(l, 'make_look', make):
            made = l.offer('lakes', ['poster', 'split', 'night', 'swipe'], write, said.append)
        self.assertEqual([m['name'] for m in made], ['night by huggingface', 'swipe by huggingface'])
        order = l.promising(True)
        self.assertEqual((order[0], order[-1]), ('swipe', 'poster'))
        self.assertNotIn('split', l.learned().worth)
        self.assertIn('split: The AI page is down.', said)
        self.assertIn("poster: the AI's look could not be used. The title is cut off.", said)
        before = l.learned().worth['swipe']
        l.pick('lakes', 'night by huggingface')                                     # the person's taste still counts most
        self.assertEqual(l.promising(True)[0], 'night')
        self.assertLess(l.learned().worth['swipe'], before)

    def test_finch_makes_texts_readable_by_itself(self):
        """What the AI really answered for a school's page and a club's: white words on light cards, dark words on a dark button."""
        answers = ['body { --page: #e0f7fa; --card: #b2ebf2; --ink: #006064; --strong: #ff6f00; --deep: #8a1038 }', 'h1, .lead { color: white } h2 { color: var(--ink) }',
                   '.card h3, .card p { color: white } .button { background: var(--deep); color: var(--ink) } .button:hover { background: var(--page); color: var(--deep) }', '.tags li { background: #ff4d00; color: #fff }']
        asked = []

        def write(prompt):
            asked.append(prompt)
            return f'```css\n{answers[len(asked) - 1]}\n```', 1
        write.short = True
        parts = {'School': [['Sunrise School', 'A garden']], 'Classes': [['Grade 1', 'Reading and play', 'https://example.com/1'], ['Grade 4', 'Science and sport', 'https://example.com/4']], 'Good to know': [['Free lunch'], ['Big garden']]}
        made = l.make_look(parts, '', 'bento', write, self.folder)
        self.assertEqual((made['wrong'], made['own'], len(asked)), ([], False, 4))         # without asking the AI again
        self.assertRegex(made['page'], r'\.card:not\(:has\(img\)\) h3 \{ color: #006064')                       # in a colour of the design where one can be read
        self.assertIn('.card:not(:has(img)) a.button:not(:hover) {', made['page'])                         # the colours under the mouse stay the AI's

    def test_cards_with_and_without_a_photo_are_mended_apart(self):
        """White is right on a photo and wrong on a light card. Found on random websites."""
        answers = ['body { --page: #f7f3ea; --card: #ffffff; --ink: #2b2118; --strong: #ff8f8f; --deep: #5a1420 }', 'h1 { color: #fff } h2 { font-weight: 800 }',
                   '.card h3, .card p { color: #fff } .button { font-weight: 700 }', '.tags li { font-weight: 700 }']
        asked = []

        def write(prompt):
            asked.append(prompt)
            return f'```css\n{answers[len(asked) - 1] if len(asked) < 5 else ""}\n```', 1
        write.short = True
        parts = {'Club': [['Hill Club', 'lake.jpg']], 'News': [['Party', 'On Friday', 'https://example.com/p', 'lake.jpg'], ['Meeting', 'On Monday'], ['Walk', 'On Sunday', 'lake.jpg']], 'Mail': [['a@example.com']]}
        made = l.make_look(parts, '', 'gallery', write, self.folder)
        self.assertEqual((made['wrong'], made['own'], len(asked)), ([], False, 4))

    def test_finchs_own_look_does_not_hide_its_faults(self):
        with patch.object(l, 'look_at', lambda text: (['a fault'], Image.new('RGB', (9, 9)))):
            self.assertEqual(l.make_look(self.parts, '', 'night', lambda prompt: ('nothing', 1), self.folder)['wrong'], ['a fault'])

    def test_one_small_fault_is_a_small_lesson(self):
        """However many styles were made with it, one fault on one page may not decide what Finch does on every other page."""
        make = lambda parts, look, style, write, folder: dict(style=style, page=style, picture=Image.new('RGB', (10, 10)), wrong=['x'] * (style == 'bento'), own=False)
        write = lambda prompt: None
        write.name, write.short = 'huggingface', True
        with patch.object(l, 'make_look', make):
            l.offer('lakes', list(l.STYLES), write, lambda line: None)
        self.assertEqual(l.promising(True)[-1], 'bento')
        self.assertGreater(l.learned().worth['bento'], -l.FROM_CHECKS)
        l.pick('lakes', 'bento by huggingface')
        self.assertEqual(l.promising(True)[0], 'bento')

    def test_the_builder_uses_the_best_style_for_ais_in_the_browser(self):
        l.learn('swipe', 'night', True)
        asked = []
        with patch.object(builder.Website, '__call__', lambda self, prompt: asked.append(prompt) or (f'```css\n{CSS}\n```', 1)):
            file, says = builder.make('lakes', builder.Website('chatgpt'), lambda line: None)
        self.assertIn(l.STYLES['swipe'], asked[0])
        self.assertIn('data:image/jpeg', file.read_text(encoding='utf-8'))
        self.assertIn('chatgpt, in the style "swipe"', says)
        self.assertTrue((self.folder / 'picture.png').exists())

    def test_the_ai_on_this_pc_gets_no_photos(self):
        parts = l.without_photos(self.parts)
        self.assertEqual((parts['Welcome'], parts['Places'][0], 'Photo credits' in parts), ([['Lake & Hills'], ['Quiet places']], ['Phewa', 'A calm lake', 'https://example.com/phewa'], False))


if __name__ == '__main__':
    unittest.main()
