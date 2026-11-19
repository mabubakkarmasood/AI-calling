import DemoLayout from '../DemoLayout';
import DemoAgentProfiles from '../components/DemoAgentProfiles';
import DemoExperience from '../components/DemoExperience';

export default function WebsiteDemo() {
  return (
    <DemoLayout>
      <DemoExperience />
      <DemoAgentProfiles />
    </DemoLayout>
  );
}
