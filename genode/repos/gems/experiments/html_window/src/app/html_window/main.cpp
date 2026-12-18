#include <QApplication>
#include <QWebEngineView>
#include <QFile>
#include <QDebug>
#include <QKeyEvent>
#include <QTimer>

// The focused WebEngine child consumes shortcut events. Handle the key
// before delivery and defer close until the current dispatch has returned.
class CounterKeys : public QObject
{
    QWidget &window;
public:
    explicit CounterKeys(QWidget &view) : window(view) { }

    bool eventFilter(QObject *, QEvent *event) override
    {
        if (event->type() != QEvent::KeyPress) return false;
        auto *key = static_cast<QKeyEvent *>(event);
        if (key->key() != Qt::Key_Q || key->modifiers() != Qt::ControlModifier)
            return false;
        QTimer::singleShot(0, &window, &QWidget::close);
        return true;
    }
};

namespace Genode { struct Parent; }
[[noreturn]] void finish_counter(Genode::Parent &, int);

int run_window(int argc, char **argv, Genode::Parent &parent)
{
    const QString role = argc > 1 ? QString::fromUtf8(argv[1]) : QString();
    const bool duo = role == "alpha" || role == "beta";
    QApplication app(argc, argv);
    QFile html("/index.html");
    if (!html.open(QIODevice::ReadOnly)) {
        qCritical() << html.errorString();
        return 1;
    }
    QWebEngineView window;
    window.setWindowTitle(duo ? "Counter " + role : "HTML window");
    CounterKeys keys(window);
    if (duo) {
        app.installEventFilter(&keys);
        window.resize(464, 480);
        QObject::connect(&window, &QWebEngineView::loadFinished, [role](bool ok) {
            qInfo() << "duo loaded" << role << ok;
        });
    }
    window.setHtml(QString::fromUtf8(html.readAll()));
    window.show();
    const int result = app.exec();
    if (duo) {
        qInfo() << "duo event loop returned" << role << result;
        finish_counter(parent, result);
    }
    return result;
}
